"""
LSTM Hyperparameter Tuning with Optuna

This script uses Optuna to find optimal hyperparameters for the multi-head 
probabilistic LSTM model with purged k-fold cross-validation.
"""

import os
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from tqdm import tqdm
import pickle
import warnings
import json
import io
import gc
import optuna
from optuna.pruners import MedianPruner
from optuna.samplers import TPESampler
from azure.storage.blob import BlobServiceClient

warnings.filterwarnings('ignore')

# Fix CUDA stream capture issues
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'max_split_size_mb:512'
os.environ['CUDA_LAUNCH_BLOCKING'] = '1'

# ============================================================================
# FIXED HYPERPARAMETERS
# ============================================================================
LOOKBACK_WINDOW = 60        # Number of timesteps for LSTM input
TRAIN_END_DATE = '2024-09-01'  # End of training data (data before this date)
K_FOLDS = 5                 # Number of folds for cross-validation
EMBARGO_PCT = 0.01          # Embargo percentage (1% of training data between folds)
NUM_WORKERS = 4             # DataLoader workers (set to 0 if issues)
SEED = 42                   # Random seed for reproducibility

# Optuna configuration
N_TRIALS = 50               # Number of hyperparameter combinations to try
N_EPOCHS_PER_TRIAL = 15     # Max epochs per trial (reduced for speed)
PATIENCE = 3                # Early stopping patience per trial

# Set random seeds
torch.manual_seed(SEED)
np.random.seed(SEED)

# GPU setup
if torch.cuda.is_available():
    device = torch.device('cuda')
    torch.backends.cudnn.enabled = False
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.cuda.empty_cache()
    torch.cuda.synchronize()
    print(f"Using GPU: {torch.cuda.get_device_name(0)}")
else:
    device = torch.device('cpu')
    print("Using CPU")

# ============================================================================
# LOAD AND PREPARE DATA
# ============================================================================
print("="*60)
print("OPTUNA HYPERPARAMETER TUNING")
print("="*60)

# Load from Azure Blob Storage
print("\nLoading from Azure Blob Storage...")
connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
blob_service_client = BlobServiceClient.from_connection_string(connection_string)

# Load config from models container
container_client = blob_service_client.get_container_client("models")
blob_client = container_client.get_blob_client("config.json")
config = json.loads(blob_client.download_blob().readall())
feature_cols = config['feature_cols']
target_cols = config['target_cols']
TICKERS = config['tickers']
print(f"  ✓ Loaded config: {len(feature_cols)} features, {len(TICKERS)} tickers")

# Load processed data from datasets container
container_client = blob_service_client.get_container_client("datasets")
blob_client = container_client.get_blob_client("processed_data.parquet")
parquet_bytes = blob_client.download_blob().readall()
df_processed = pd.read_parquet(io.BytesIO(parquet_bytes))
print(f"  ✓ Loaded processed_data.parquet: {len(df_processed):,} rows")

# Filter to target tickers only
df_processed = df_processed[df_processed['ticker'].isin(TICKERS)].copy()
print(f"  ✓ Filtered to {len(TICKERS)} tickers: {len(df_processed):,} rows")

# ============================================================================
# HELPER FUNCTION TO CREATE SEQUENCES
# ============================================================================
def create_sequences(lookback_window):
    """Create sequences with specified lookback window."""
    # Create ticker-to-id mapping
    ticker_to_id = {ticker: i for i, ticker in enumerate(TICKERS)}
    
    X_all, y_all, ticker_ids_all, dates_all = [], [], [], []
    
    for ticker in TICKERS:
        df_ticker = df_processed[df_processed['ticker'] == ticker].sort_values('date').reset_index(drop=True)
        
        # Create sliding windows
        for i in range(len(df_ticker) - lookback_window):
            # Extract sequence of features
            seq_features = df_ticker.iloc[i:i+lookback_window][feature_cols]
            
            # Extract targets at end of sequence
            seq_targets = df_ticker.iloc[i+lookback_window][target_cols]
            
            # Skip if any NaN in sequence or targets
            if seq_features.isna().any().any() or seq_targets.isna().any():
                continue
            
            # Convert to numpy arrays after NaN check
            seq_features = seq_features.values
            seq_targets = seq_targets.values
            
            X_all.append(seq_features)
            y_all.append(seq_targets)
            ticker_ids_all.append(ticker_to_id[ticker])
            dates_all.append(df_ticker.iloc[i+lookback_window]['date'])
    
    # Convert to arrays
    X = np.array(X_all, dtype=np.float32)
    y = np.array(y_all, dtype=np.float32)
    ticker_ids = np.array(ticker_ids_all, dtype=np.int64)
    dates = pd.to_datetime(dates_all)
    
    # Filter to training period
    train_end_date = pd.Timestamp(TRAIN_END_DATE, tz='UTC')
    if dates.tz is None:
        dates = dates.tz_localize('UTC')
    
    train_mask = dates < train_end_date
    X_train = X[train_mask]
    y_train = y[train_mask]
    ticker_ids_train = ticker_ids[train_mask]
    dates_train = dates[train_mask]
    
    return X_train, y_train, ticker_ids_train, dates_train

print("\nSequence creation function ready (will be called per trial with different lookback windows)")

# ============================================================================
# PURGED K-FOLD CROSS VALIDATION
# ============================================================================
class PurgedKFold:
    """Purged K-Fold cross-validation for time series with overlapping labels."""
    def __init__(self, n_splits=5, embargo_pct=0.01):
        self.n_splits = n_splits
        self.embargo_pct = embargo_pct
    
    def split(self, X, y, dates):
        n_samples = len(X)
        embargo_size = int(n_samples * self.embargo_pct)
        
        # Sort by date to ensure chronological order
        sorted_idx = np.argsort(dates)
        
        # Calculate fold size
        fold_size = n_samples // self.n_splits
        
        for fold in range(self.n_splits):
            # Test fold indices
            test_start = fold * fold_size
            test_end = test_start + fold_size if fold < self.n_splits - 1 else n_samples
            test_idx = sorted_idx[test_start:test_end]
            
            # Embargo: remove samples immediately after test fold
            embargo_end = min(test_end + embargo_size, n_samples)
            
            # Purging: remove training samples whose labels overlap with test period
            max_horizon_days = 30  # Maximum prediction horizon
            
            test_start_date = dates[test_idx[0]]
            purge_start = test_start_date - pd.Timedelta(days=max_horizon_days)
            
            # Train indices with purging
            before_test_mask = dates[sorted_idx[:test_start]] < purge_start
            train_before = sorted_idx[:test_start][before_test_mask]
            
            after_test = sorted_idx[embargo_end:] if embargo_end < n_samples else np.array([], dtype=int)
            
            # Combine training indices
            if len(after_test) > 0:
                train_idx = np.concatenate([train_before, after_test])
            else:
                train_idx = train_before
            
            yield train_idx, test_idx

# ============================================================================
# DATASET
# ============================================================================
class StockSequenceDataset(Dataset):
    def __init__(self, X, y, ticker_ids):
        self.X = torch.FloatTensor(X)
        self.y = torch.FloatTensor(y)
        self.ticker_ids = torch.LongTensor(ticker_ids)
    
    def __len__(self):
        return len(self.X)
    
    def __getitem__(self, idx):
        return self.X[idx], self.y[idx], self.ticker_ids[idx]

# ============================================================================
# MODEL DEFINITION
# ============================================================================
class MultiHeadProbabilisticLSTM(nn.Module):
    def __init__(self, num_tickers, ticker_emb_dim, num_features, hidden_size, num_layers, dropout):
        super(MultiHeadProbabilisticLSTM, self).__init__()
        
        self.ticker_embedding = nn.Embedding(num_tickers, ticker_emb_dim)
        
        self.lstm = nn.LSTM(
            input_size=num_features + ticker_emb_dim,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0
        )
        
        self.dropout = nn.Dropout(dropout)
        
        num_targets = len(target_cols)
        self.heads = nn.ModuleList([nn.Linear(hidden_size, 2) for _ in range(num_targets)])
        
        self._init_weights()
    
    def _init_weights(self):
        for name, param in self.named_parameters():
            if 'weight' in name:
                nn.init.xavier_normal_(param)
            elif 'bias' in name:
                nn.init.constant_(param, 0.0)
    
    def forward(self, x, ticker_ids):
        batch_size, seq_len, _ = x.shape
        
        ticker_emb = self.ticker_embedding(ticker_ids)
        ticker_emb = ticker_emb.unsqueeze(1).repeat(1, seq_len, 1)
        
        x_combined = torch.cat([x, ticker_emb], dim=-1)
        
        lstm_out, _ = self.lstm(x_combined)
        last_hidden = lstm_out[:, -1, :]
        
        last_hidden = self.dropout(last_hidden)
        
        outputs = [head(last_hidden) for head in self.heads]
        
        return outputs

# ============================================================================
# LOSS FUNCTION
# ============================================================================
def gaussian_nll_loss(outputs, targets):
    total_loss = 0
    for i, output in enumerate(outputs):
        mean = output[:, 0]
        log_var = output[:, 1]
        target = targets[:, i]
        
        log_var = torch.clamp(log_var, min=-5, max=5)
        
        loss = 0.5 * (log_var + torch.exp(-log_var) * (target - mean) ** 2)
        total_loss += loss.mean()
    return total_loss

# ============================================================================
# OBJECTIVE FUNCTION FOR OPTUNA
# ============================================================================
def objective(trial):
    """
    Optuna objective function to minimize.
    Returns average validation loss across k-folds.
    """
    
    # Suggest hyperparameters
    lookback_window = trial.suggest_int('lookback_window', 30, 90, step=10)
    hidden_size = trial.suggest_int('hidden_size', 16, 128, step=16)
    num_layers = trial.suggest_int('num_layers', 1, 2)
    ticker_emb_dim = trial.suggest_int('ticker_emb_dim', 4, 16, step=4)
    learning_rate = trial.suggest_float('learning_rate', 1e-4, 1e-3, log=True)
    weight_decay = trial.suggest_float('weight_decay', 1e-5, 1e-3, log=True)
    batch_size = trial.suggest_categorical('batch_size', [16, 32, 64, 128])
    dropout = trial.suggest_float('dropout', 0.1, 0.5)
    
    # Log trial information
    print(f"\n{'='*60}")
    print(f"TRIAL {trial.number + 1}/{N_TRIALS}")
    print(f"{'='*60}")
    print(f"Hyperparameters:")
    print(f"  lookback_window: {lookback_window}")
    print(f"  hidden_size: {hidden_size}")
    print(f"  num_layers: {num_layers}")
    print(f"  ticker_emb_dim: {ticker_emb_dim}")
    print(f"  learning_rate: {learning_rate:.6f}")
    print(f"  weight_decay: {weight_decay:.6f}")
    print(f"  batch_size: {batch_size}")
    print(f"  dropout: {dropout}")
    
    # Create sequences with trial's lookback window
    print(f"\nCreating sequences with lookback_window={lookback_window}...")
    X_train_all, y_train_all, ticker_ids_train_all, dates_train_all = create_sequences(lookback_window)
    print(f"  ✓ Created {len(X_train_all):,} sequences")
    
    # Create model
    model = MultiHeadProbabilisticLSTM(
        num_tickers=len(TICKERS),
        ticker_emb_dim=ticker_emb_dim,
        num_features=len(feature_cols),
        hidden_size=hidden_size,
        num_layers=num_layers,
        dropout=dropout
    ).to(device)
    
    optimizer = optim.Adam(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=2)
    
    # Initialize k-fold splitter
    kfold = PurgedKFold(n_splits=K_FOLDS, embargo_pct=EMBARGO_PCT)
    
    # Store best validation loss for each fold
    fold_best_losses = []
    
    print(f"\nStarting K-Fold Cross-Validation...")
    
    # Iterate through each fold
    for fold_idx, (train_idx, val_idx) in enumerate(kfold.split(X_train_all, y_train_all, dates_train_all)):
        print(f"\n{'='*60}")
        print(f"FOLD {fold_idx+1}/{K_FOLDS}")
        print(f"{'='*60}")
        
        # Get fold data
        X_train_fold = X_train_all[train_idx]
        y_train_fold = y_train_all[train_idx]
        ticker_ids_train_fold = ticker_ids_train_all[train_idx]
        
        X_val_fold = X_train_all[val_idx]
        y_val_fold = y_train_all[val_idx]
        ticker_ids_val_fold = ticker_ids_train_all[val_idx]
        
        print(f"Train samples: {len(X_train_fold):,} | Val samples: {len(X_val_fold):,}")
        
        # Create NEW model for this fold
        fold_model = MultiHeadProbabilisticLSTM(
            num_tickers=len(TICKERS),
            ticker_emb_dim=ticker_emb_dim,
            num_features=len(feature_cols),
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout
        ).to(device)
        
        fold_optimizer = optim.Adam(fold_model.parameters(), lr=learning_rate, weight_decay=weight_decay)
        fold_scheduler = optim.lr_scheduler.ReduceLROnPlateau(fold_optimizer, mode='min', factor=0.5, patience=2)
        
        # Create datasets and loaders
        train_dataset = StockSequenceDataset(X_train_fold, y_train_fold, ticker_ids_train_fold)
        val_dataset = StockSequenceDataset(X_val_fold, y_val_fold, ticker_ids_val_fold)
        
        train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True,
                                 num_workers=NUM_WORKERS, pin_memory=(device.type == 'cuda'))
        val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False,
                               num_workers=NUM_WORKERS, pin_memory=(device.type == 'cuda'))
        
        # Training loop for this fold
        best_fold_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(N_EPOCHS_PER_TRIAL):
            # Training
            fold_model.train()
            train_loss = 0
            for X_batch, y_batch, ticker_ids_batch in train_loader:
                X_batch = X_batch.to(device)
                y_batch = y_batch.to(device)
                ticker_ids_batch = ticker_ids_batch.to(device)
                
                outputs = fold_model(X_batch, ticker_ids_batch)
                loss = gaussian_nll_loss(outputs, y_batch)
                
                fold_optimizer.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(fold_model.parameters(), max_norm=1.0)
                fold_optimizer.step()
                
                train_loss += loss.item()
            
            train_loss /= len(train_loader)
            
            # Validation
            fold_model.eval()
            val_loss = 0
            with torch.no_grad():
                for X_batch, y_batch, ticker_ids_batch in val_loader:
                    X_batch = X_batch.to(device)
                    y_batch = y_batch.to(device)
                    ticker_ids_batch = ticker_ids_batch.to(device)
                    
                    outputs = fold_model(X_batch, ticker_ids_batch)
                    loss = gaussian_nll_loss(outputs, y_batch)
                    
                    val_loss += loss.item()
            
            val_loss /= len(val_loader)
            
            fold_scheduler.step(val_loss)
            
            # Log progress
            print(f"  Epoch {epoch+1:2d}/{N_EPOCHS_PER_TRIAL} | Train Loss: {train_loss:.6f} | Val Loss: {val_loss:.6f}", end='')
            
            # Early stopping for this fold
            if val_loss < best_fold_loss:
                best_fold_loss = val_loss
                patience_counter = 0
                print(f" ✓")
            else:
                patience_counter += 1
                print(f" (patience: {patience_counter}/{PATIENCE})")
                if patience_counter >= PATIENCE:
                    print(f"  ⏹ Early stopping for this fold")
                    break
        
        fold_best_losses.append(best_fold_loss)
        print(f"\nFold {fold_idx+1} Best Val Loss: {best_fold_loss:.6f}")
        
        # Report intermediate value for pruning (average so far)
        current_avg = np.mean(fold_best_losses)
        trial.report(current_avg, fold_idx)
        
        # Handle pruning
        if trial.should_prune():
            print(f"\n✂ Trial pruned after fold {fold_idx+1}")
            raise optuna.TrialPruned()
        
        # Cleanup
        del fold_model, fold_optimizer, fold_scheduler
        del train_dataset, val_dataset, train_loader, val_loader
        del X_train_fold, y_train_fold, X_val_fold, y_val_fold
        if device.type == 'cuda':
            torch.cuda.empty_cache()
        gc.collect()
    
    # Average across all folds
    avg_val_loss = np.mean(fold_best_losses)
    print(f"\n{'='*60}")
    print(f"TRIAL {trial.number + 1} COMPLETE")
    print(f"{'='*60}")
    print(f"Fold losses: {[f'{loss:.6f}' for loss in fold_best_losses]}")
    print(f"Average Val Loss: {avg_val_loss:.6f}")
    
    return avg_val_loss

# ============================================================================
# RUN OPTUNA STUDY
# ============================================================================
print("\n" + "="*60)
print("STARTING OPTUNA STUDY")
print("="*60)
print(f"Number of trials: {N_TRIALS}")
print(f"Epochs per trial: {N_EPOCHS_PER_TRIAL}")
print(f"K-folds: {K_FOLDS}")
print(f"Embargo: {EMBARGO_PCT*100:.1f}%")

# Create study with SQLite storage
storage_name = "sqlite:///optuna_study.db"
study_name = "lstm_hyperparameter_optimization"

study = optuna.create_study(
    study_name=study_name,
    storage=storage_name,
    direction='minimize',
    sampler=TPESampler(seed=SEED),
    pruner=MedianPruner(n_startup_trials=5, n_warmup_steps=3),
    load_if_exists=True  # Resume if study already exists
)

print(f"Study storage: {storage_name}")
print(f"Study name: {study_name}")

# Run optimization
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=True)

# ============================================================================
# RESULTS
# ============================================================================
print("\n" + "="*60)
print("OPTIMIZATION RESULTS")
print("="*60)

print(f"Best trial: {study.best_trial.number}")
print(f"Best validation loss: {study.best_value:.6f}")
print("\nBest hyperparameters:")
for key, value in study.best_params.items():
    print(f"  {key}: {value}")

# Save results
results_df = study.trials_dataframe()
results_df.to_csv('optuna_results.csv', index=False)
print("\n  ✓ Saved optuna_results.csv")

# Save best hyperparameters
with open('best_hyperparameters.json', 'w') as f:
    json.dump(study.best_params, f, indent=2)
print("  ✓ Saved best_hyperparameters.json")

# Create visualization of optimization history
try:
    import plotly.graph_objects as go
    
    # Optimization history
    fig = optuna.visualization.plot_optimization_history(study)
    fig.write_html('optuna_history.html')
    print("  ✓ Saved optuna_history.html")
    
    # Parameter importances
    fig = optuna.visualization.plot_param_importances(study)
    fig.write_html('optuna_importances.html')
    print("  ✓ Saved optuna_importances.html")
    
    # Parallel coordinate plot
    fig = optuna.visualization.plot_parallel_coordinate(study)
    fig.write_html('optuna_parallel.html')
    print("  ✓ Saved optuna_parallel.html")
except ImportError:
    print("  (Plotly not available - skipping visualizations)")

# Upload to Azure Blob Storage
print("\n" + "="*60)
print("UPLOADING RESULTS TO AZURE")
print("="*60)

models_container = blob_service_client.get_container_client("models")

# Upload best hyperparameters
with open('best_hyperparameters.json', 'rb') as f:
    models_container.upload_blob(name='best_hyperparameters_optuna.json', data=f, overwrite=True)
print("  ✓ Uploaded best_hyperparameters_optuna.json")

# Upload results
with open('optuna_results.csv', 'rb') as f:
    models_container.upload_blob(name='optuna_results.csv', data=f, overwrite=True)
print("  ✓ Uploaded optuna_results.csv")

print("\n" + "="*60)
print("OPTIMIZATION COMPLETE")
print("="*60)
print(f"Best validation loss: {study.best_value:.6f}")
print(f"Number of completed trials: {len(study.trials)}")
print(f"Number of pruned trials: {len([t for t in study.trials if t.state == optuna.trial.TrialState.PRUNED])}")
