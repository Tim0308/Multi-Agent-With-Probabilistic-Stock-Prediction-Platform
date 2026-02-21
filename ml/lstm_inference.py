"""
LSTM Inference Script for Real-Time Stock Return Prediction

This script provides a simple interface to get probabilistic predictions
for a stock given a ticker and date. It automatically fetches the required
60-day window from Azure Blob Storage.

Usage:
    from lstm_inference import LSTMPredictor
    
    predictor = LSTMPredictor()
    predictions = predictor.predict(ticker='AAPL', current_date='2025-09-25')
    
    print(predictions)
    # {
    #   '1d': {'mean': 0.002, 'variance': 0.001, 'prob_positive': 0.58},
    #   '7d': {'mean': 0.015, 'variance': 0.008, 'prob_positive': 0.63},
    #   '14d': {'mean': 0.025, 'variance': 0.015, 'prob_positive': 0.66},
    #   '30d': {'mean': 0.045, 'variance': 0.035, 'prob_positive': 0.71}
    # }
"""

import os
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import pickle
import json
import warnings
from typing import Dict, Optional
from datetime import datetime, timedelta
from azure.storage.blob import BlobServiceClient
from io import BytesIO
import scipy.stats as stats

warnings.filterwarnings('ignore')

# Azure Blob Storage configuration (same as lstm_testset.py)
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
MODEL_CONTAINER = "models"
DATASETS_CONTAINER = "datasets"
PROCESSED_DATA_BLOB = "processed_data.parquet"


class LSTMModel(nn.Module):
    """LSTM model with ticker embeddings and multi-head output."""
    
    def __init__(self, input_size, hidden_size, num_layers, num_tickers,
                 ticker_emb_dim, num_targets, dropout=0.5):
        super(LSTMModel, self).__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        # Ticker embedding
        self.ticker_embedding = nn.Embedding(num_tickers, ticker_emb_dim)
        
        # LSTM layer
        self.lstm = nn.LSTM(
            input_size=input_size + ticker_emb_dim,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0
        )
        
        # Multi-head output: mean and log-variance for each target
        self.heads = nn.ModuleList([
            nn.Linear(hidden_size, 2) for _ in range(num_targets)
        ])
    
    def forward(self, x, ticker_ids):
        batch_size, seq_len, _ = x.size()
        
        # Get ticker embeddings and expand to match sequence length
        ticker_emb = self.ticker_embedding(ticker_ids)
        ticker_emb = ticker_emb.unsqueeze(1).expand(-1, seq_len, -1)
        
        # Concatenate features with ticker embeddings
        x = torch.cat([x, ticker_emb], dim=2)
        
        # LSTM forward
        lstm_out, _ = self.lstm(x)
        
        # Use only the last time step
        last_hidden = lstm_out[:, -1, :]
        
        # Multi-head output: each head predicts (mean, log_var)
        outputs = []
        for head in self.heads:
            out = head(last_hidden)
            outputs.append(out)
        
        return outputs


class LSTMPredictor:
    """
    LSTM-based stock return predictor with probabilistic outputs.
    
    Provides mean and variance predictions for 1-day, 7-day, 14-day, and 30-day
    future returns based on ticker and current date (automatically fetches 60-day window).
    """
    
    def __init__(self):
        """
        Initialize the predictor and load model artifacts from Azure.
        """
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        print(f"Using device: {self.device}")
        
        # Initialize Azure Blob clients
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        self.datasets_container = blob_service_client.get_container_client(DATASETS_CONTAINER)
        self.models_container = blob_service_client.get_container_client(MODEL_CONTAINER)
        
        # Load processed data once (cached in memory)
        print("Loading processed data from Azure...")
        self.processed_data = self._load_processed_data()
        print(f"Loaded {len(self.processed_data)} rows of processed data")
        
        # Load model artifacts
        print("Loading model artifacts from Azure...")
        self._load_model_artifacts()
        
        # Bias corrections REMOVED 
        self.bias_corrections = {
            '1d': 0.0,
            '7d': 0.0,
            '14d': 0.0,
            '30d': 0.0
        }
        
        # Calibration ratios from test results (scale variance to fix overconfidence)
        # These are more stable across market regimes than bias corrections.
        # Calculated as: Mean Variance / MSE
        # Values > 1 mean model is overconfident (variance too small)
        self.calibration_ratios = {
            '1d': 0.040729 / 0.001846,   # 22.06x too confident
            '7d': 0.067799 / 0.011178,   # 6.07x too confident
            '14d': 0.051027 / 0.024397,  # 2.09x too confident
            '30d': 0.106464 / 0.058873   # 1.81x too confident
        }
        
        # NOTE: For reference, test set bias was:
        # '1d': +1.06%, '7d': +2.58%, '14d': +4.19%, '30d': +8.50%
        # These are NOT applied because test set was a bull market.
        
        print("Predictor initialized successfully!")
    
    def _load_processed_data(self) -> pd.DataFrame:
        """Load processed data from Azure Blob Storage."""
        blob_client = self.datasets_container.get_blob_client(PROCESSED_DATA_BLOB)
        blob_data = blob_client.download_blob().readall()
        df = pd.read_parquet(BytesIO(blob_data))
        
        # Ensure date column is datetime
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'])
        
        return df
    
    def _load_model_artifacts(self):
        """Load model metadata, ticker mapping, config, and weights from Azure."""
        # Load metadata
        metadata_blob = self.models_container.get_blob_client('model_metadata.pkl')
        metadata_data = metadata_blob.download_blob().readall()
        self.metadata = pickle.loads(metadata_data)
        
        self.lookback_window = self.metadata['lookback_window']
        self.hidden_size = self.metadata['hidden_size']
        self.num_layers = self.metadata['num_layers']
        self.ticker_emb_dim = self.metadata['ticker_emb_dim']
        self.feature_cols = self.metadata['feature_cols']
        self.target_cols = self.metadata['target_cols']
        
        # Load ticker mapping
        ticker_blob = self.models_container.get_blob_client('ticker_to_id.pkl')
        ticker_data = ticker_blob.download_blob().readall()
        self.ticker_to_id = pickle.loads(ticker_data)
        
        # Load config
        config_blob = self.models_container.get_blob_client('config.json')
        config_data = config_blob.download_blob().readall()
        config = json.loads(config_data)
        
        # Build model
        self.model = LSTMModel(
            input_size=len(self.feature_cols),
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            num_tickers=len(self.ticker_to_id),
            ticker_emb_dim=self.ticker_emb_dim,
            num_targets=len(self.target_cols),
            dropout=config.get('dropout', 0.5)
        ).to(self.device)
        
        # Load weights
        weights_blob = self.models_container.get_blob_client('best_lstm_model.pth')
        weights_data = weights_blob.download_blob().readall()
        state_dict = torch.load(BytesIO(weights_data), map_location=self.device)
        self.model.load_state_dict(state_dict)
        self.model.eval()
        
        print(f"Model loaded: {self.hidden_size} hidden units, {len(self.ticker_to_id)} tickers, {len(self.target_cols)} targets")
    
    def _get_60day_window(self, ticker: str, current_date: str) -> Optional[pd.DataFrame]:
        """
        Fetch 60-day window from processed data for the given ticker and date.
        
        Args:
            ticker: Stock ticker symbol (e.g., 'AAPL')
            current_date: Current date in 'YYYY-MM-DD' format
            
        Returns:
            DataFrame with 60 days of features, or None if insufficient data
        """
        # Convert current_date to datetime with UTC timezone (to match processed data)
        end_date = pd.to_datetime(current_date, utc=True)
        
        # Filter data for this ticker
        ticker_data = self.processed_data[self.processed_data['ticker'] == ticker].copy()
        
        if len(ticker_data) == 0:
            raise ValueError(f"No data found for ticker '{ticker}'")
        
        # Get data up to and including current_date
        ticker_data = ticker_data[ticker_data['date'] <= end_date]
        
        # Sort by date and get last 60 rows
        ticker_data = ticker_data.sort_values('date').tail(self.lookback_window)
        
        if len(ticker_data) < self.lookback_window:
            return None
        
        return ticker_data
    
    def predict(self, ticker: str, current_date: str) -> Dict[str, Dict[str, float]]:
        """
        Get probabilistic predictions for a stock.
        
        Args:
            ticker: Stock ticker symbol (e.g., 'AAPL')
            current_date: Current date in 'YYYY-MM-DD' format
            
        Returns:
            Dictionary mapping time periods to {'mean': float, 'variance': float, 'prob_positive': float}
            
        Example:
            >>> predictor = LSTMPredictor()
            >>> predictions = predictor.predict('AAPL', '2025-09-25')
            >>> print(predictions['30d'])
            {'mean': 0.045, 'variance': 0.035, 'prob_positive': 0.71}
        """
        # Validate ticker
        if ticker not in self.ticker_to_id:
            available = ', '.join(sorted(self.ticker_to_id.keys())[:10]) + '...'
            raise ValueError(f"Ticker '{ticker}' not in training data. Available: {available}")
        
        # Get 60-day window
        df_window = self._get_60day_window(ticker, current_date)
        
        if df_window is None:
            raise ValueError(f"Insufficient data for {ticker} ending at {current_date}. Need {self.lookback_window} days.")
        
        # Extract features
        features = df_window[self.feature_cols].values
        
        # Convert to tensor
        x = torch.FloatTensor(features).unsqueeze(0).to(self.device)  # (1, 60, num_features)
        ticker_id = torch.LongTensor([self.ticker_to_id[ticker]]).to(self.device)
        
        # Run inference
        with torch.no_grad():
            outputs = self.model(x, ticker_id)
        
        # Parse outputs and apply corrections
        results = {}
        horizons = [col.replace('ret_', '') for col in self.target_cols]
        
        for i, horizon in enumerate(horizons):
            mean, log_var = outputs[i][0].cpu().numpy()
            variance = np.exp(log_var)
            
            # Apply bias correction (shift mean)
            corrected_mean = mean + self.bias_corrections[horizon]
            
            # Apply calibration correction (scale variance)
            corrected_variance = variance * self.calibration_ratios[horizon]
            
            # Calculate probability of positive return
            # P(return > 0) using normal distribution
            std = np.sqrt(corrected_variance)
            prob_positive = 1 - stats.norm.cdf(0, loc=corrected_mean, scale=std)
            
            results[horizon] = {
                'mean': float(corrected_mean),
                'variance': float(corrected_variance),
                'prob_positive': float(prob_positive)
            }
        
        return results


def main():
    """Example usage of the LSTMPredictor."""
    print("=" * 60)
    print("LSTM Inference Example")
    print("=" * 60)
    
    # Initialize predictor
    predictor = LSTMPredictor()
    
    # Example: Get predictions for AAPL on 2025-09-25
    ticker = 'AAPL'
    current_date = '2025-09-25'
    
    print(f"\nGetting predictions for {ticker} on {current_date}...")
    predictions = predictor.predict(ticker, current_date)
    
    print("\nPredictions:")
    print("-" * 60)
    for horizon, pred in predictions.items():
        mean_pct = pred['mean'] * 100
        std_pct = np.sqrt(pred['variance']) * 100
        prob_pct = pred['prob_positive'] * 100
        print(f"{horizon:>3s}: Mean = {mean_pct:+6.2f}%, Std = {std_pct:5.2f}%, P(>0%) = {prob_pct:5.1f}%")
    
    print("\n" + "=" * 60)
    
    # Example with multiple tickers
    print("\nTesting multiple tickers...")
    test_tickers = ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'AMZN']
    
    for ticker in test_tickers:
        try:
            preds = predictor.predict(ticker, current_date)
            mean_30d = preds['30d']['mean'] * 100
            print(f"{ticker:5s}: 30-day mean return = {mean_30d:+6.2f}%")
        except Exception as e:
            print(f"{ticker:5s}: Error - {str(e)}")
    
    print("=" * 60)


if __name__ == '__main__':
    main()
