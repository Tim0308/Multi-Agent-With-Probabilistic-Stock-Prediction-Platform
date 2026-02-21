"""
LSTM Test Script for Multi-Head Probabilistic Stock Return Prediction

This script evaluates the trained LSTM model on the held-out test set
(data after TRAIN_END_DATE = '2024-09-01').

Outputs:
- Test set loss (Gaussian NLL)
- Per-horizon metrics (MSE, MAE, Sharpe-like ratio)
- Per-ticker performance breakdown
- Prediction vs actual scatter plots
- Confidence calibration analysis
"""

import os
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from tqdm import tqdm
import pickle
import warnings
import json
import io
import matplotlib.pyplot as plt
import seaborn as sns
from azure.storage.blob import BlobServiceClient

warnings.filterwarnings('ignore')

# Fix CUDA stream capture issues
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'max_split_size_mb:512'
os.environ['CUDA_LAUNCH_BLOCKING'] = '1'

# ============================================================================
# CONFIGURATION
# ============================================================================
LOOKBACK_WINDOW = 60
TRAIN_END_DATE = '2024-09-01'
BATCH_SIZE = 64
NUM_WORKERS = 4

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
# LOAD MODEL METADATA
# ============================================================================
print("="*60)
print("LSTM TEST PIPELINE")
print("="*60)

print("\nLoading model metadata...")
with open('model_metadata.pkl', 'rb') as f:
    metadata = pickle.load(f)

HIDDEN_SIZE = metadata['hidden_size']
NUM_LAYERS = metadata['num_layers']
TICKER_EMB_DIM = metadata['ticker_emb_dim']
DROPOUT = 0.5  # Doesn't matter for inference, but needed for model architecture
feature_cols = metadata['feature_cols']
target_cols = metadata['target_cols']

print(f"  ✓ Model trained with {metadata['num_features']} features")
print(f"  ✓ Hidden size: {HIDDEN_SIZE}, Layers: {NUM_LAYERS}")
print(f"  ✓ Ticker embedding dim: {TICKER_EMB_DIM}")
print(f"  ✓ Best validation loss: {metadata['best_val_loss']:.6f}")
print(f"  ✓ Training end date: {metadata['train_end_date']}")

# ============================================================================
# LOAD DATA
# ============================================================================
print("\nLoading from Azure Blob Storage...")
connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
blob_service_client = BlobServiceClient.from_connection_string(connection_string)

# Load config from models container
container_client = blob_service_client.get_container_client("models")
blob_client = container_client.get_blob_client("config.json")
config = json.loads(blob_client.download_blob().readall())
TICKERS = config['tickers']
print(f"  ✓ Loaded config: {len(TICKERS)} tickers")

# Load processed data from datasets container
container_client = blob_service_client.get_container_client("datasets")
blob_client = container_client.get_blob_client("processed_data.parquet")
parquet_bytes = blob_client.download_blob().readall()
df_processed = pd.read_parquet(io.BytesIO(parquet_bytes))
print(f"  ✓ Loaded processed_data.parquet: {len(df_processed):,} rows")

# Filter to target tickers only
df_processed = df_processed[df_processed['ticker'].isin(TICKERS)].copy()
print(f"  ✓ Filtered to {len(TICKERS)} tickers: {len(df_processed):,} rows")

# Load ticker mapping
with open('ticker_to_id.pkl', 'rb') as f:
    ticker_to_id = pickle.load(f)
print(f"  ✓ Loaded ticker mapping")

# ============================================================================
# CREATE TEST SEQUENCES
# ============================================================================
print("\nCreating test sequences...")

X_all, y_all, ticker_ids_all, dates_all, tickers_all = [], [], [], [], []

for ticker in tqdm(TICKERS, desc="Building test sequences"):
    df_ticker = df_processed[df_processed['ticker'] == ticker].sort_values('date').reset_index(drop=True)
    
    # Create sliding windows
    for i in range(len(df_ticker) - LOOKBACK_WINDOW):
        # Extract sequence of features (60 timesteps)
        seq_features = df_ticker.iloc[i:i+LOOKBACK_WINDOW][feature_cols]
        
        # Extract targets at end of sequence
        seq_targets = df_ticker.iloc[i+LOOKBACK_WINDOW][target_cols]
        seq_date = df_ticker.iloc[i+LOOKBACK_WINDOW]['date']
        
        # Skip if any NaN in sequence or targets
        if seq_features.isna().any().any() or seq_targets.isna().any():
            continue
        
        # Convert to numpy arrays after NaN check
        seq_features = seq_features.values
        seq_targets = seq_targets.values
        
        X_all.append(seq_features)
        y_all.append(seq_targets)
        ticker_ids_all.append(ticker_to_id[ticker])
        dates_all.append(seq_date)
        tickers_all.append(ticker)

# Convert to arrays
X = np.array(X_all, dtype=np.float32)
y = np.array(y_all, dtype=np.float32)
ticker_ids = np.array(ticker_ids_all, dtype=np.int64)
dates = pd.to_datetime(dates_all)
tickers_array = np.array(tickers_all)

print(f"  Total sequences: {len(X):,}")
print(f"  Date range: {dates.min()} to {dates.max()}")

# Filter to test set only (data >= TRAIN_END_DATE)
train_end_date = pd.Timestamp(TRAIN_END_DATE, tz='UTC')
if dates.tz is None:
    dates = dates.tz_localize('UTC')

test_mask = dates >= train_end_date

X_test = X[test_mask]
y_test = y[test_mask]
ticker_ids_test = ticker_ids[test_mask]
dates_test = dates[test_mask]
tickers_test = tickers_array[test_mask]

print(f"\nTest set (>= {TRAIN_END_DATE}):")
print(f"  Test sequences: {len(X_test):,}")
print(f"  Date range: {dates_test.min()} to {dates_test.max()}")
print(f"  X_test shape: {X_test.shape}")
print(f"  y_test shape: {y_test.shape}")

# ============================================================================
# PYTORCH DATASET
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

test_dataset = StockSequenceDataset(X_test, y_test, ticker_ids_test)
pin_memory = (device.type == 'cuda')
test_loader = DataLoader(test_dataset, batch_size=BATCH_SIZE, shuffle=False,
                         num_workers=NUM_WORKERS, pin_memory=pin_memory)

# ============================================================================
# MODEL DEFINITION (Same as training)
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
        
        # Create one prediction head per target (dynamically based on target_cols)
        # Each head outputs [mean, log_variance] for Gaussian NLL
        num_targets = 4  # Will be replaced by len(target_cols) in future update
        self.heads = nn.ModuleList([nn.Linear(hidden_size, 2) for _ in range(num_targets)])
    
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
# LOAD TRAINED MODEL
# ============================================================================
print("\nLoading best model...")
model = MultiHeadProbabilisticLSTM(
    num_tickers=len(TICKERS),
    ticker_emb_dim=TICKER_EMB_DIM,
    num_features=len(feature_cols),
    hidden_size=HIDDEN_SIZE,
    num_layers=NUM_LAYERS,
    dropout=DROPOUT
).to(device)

model.load_state_dict(torch.load('best_lstm_model.pth', map_location=device))
model.eval()
print("  ✓ Loaded best_lstm_model.pth")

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
# EVALUATE ON TEST SET
# ============================================================================
print("\n" + "="*60)
print("EVALUATING ON TEST SET")
print("="*60)

num_targets = len(target_cols)  # Dynamically based on target_cols
test_loss = 0
all_predictions = [[] for _ in range(num_targets)]
all_variances = [[] for _ in range(num_targets)]
all_targets = [[] for _ in range(num_targets)]

with torch.no_grad():
    for X_batch, y_batch, ticker_ids_batch in tqdm(test_loader, desc="Testing"):
        X_batch = X_batch.to(device)
        y_batch = y_batch.to(device)
        ticker_ids_batch = ticker_ids_batch.to(device)
        
        outputs = model(X_batch, ticker_ids_batch)
        loss = gaussian_nll_loss(outputs, y_batch)
        
        test_loss += loss.item()
        
        # Collect predictions and targets for each head
        for i, output in enumerate(outputs):
            mean = output[:, 0].cpu().numpy()
            log_var = output[:, 1].cpu().numpy()
            variance = np.exp(log_var)
            target = y_batch[:, i].cpu().numpy()
            
            all_predictions[i].extend(mean)
            all_variances[i].extend(variance)
            all_targets[i].extend(target)

test_loss /= len(test_loader)

# Convert to numpy arrays
num_targets = len(target_cols)  # Dynamically based on target_cols
for i in range(num_targets):
    all_predictions[i] = np.array(all_predictions[i])
    all_variances[i] = np.array(all_variances[i])
    all_targets[i] = np.array(all_targets[i])

print(f"\nTest Loss (Gaussian NLL): {test_loss:.6f}")
print(f"Validation Loss (from training): {metadata['best_val_loss']:.6f}")
print(f"Difference: {test_loss - metadata['best_val_loss']:.6f}")

# ============================================================================
# COMPUTE METRICS PER HORIZON
# ============================================================================
print("\n" + "="*60)
print("METRICS PER PREDICTION HORIZON")
print("="*60)

# Create horizon names dynamically from target_cols
# target_cols should be like ['ret_1d', 'ret_7d', 'ret_14d', 'ret_30d']
horizons = [col.replace('ret_', '') for col in target_cols]  # e.g., ['1d', '7d', '14d', '30d']
horizon_names = [h.replace('d', '-day') for h in horizons]  # e.g., ['1-day', '7-day', '14-day', '30-day']

for i, horizon in enumerate(horizon_names):
    pred = all_predictions[i]
    target = all_targets[i]
    var = all_variances[i]
    
    # Basic metrics
    mse = np.mean((pred - target) ** 2)
    rmse = np.sqrt(mse)
    mae = np.mean(np.abs(pred - target))
    
    # Directional accuracy (sign prediction)
    pred_direction = np.sign(pred)
    actual_direction = np.sign(target)
    direction_accuracy = np.mean(pred_direction == actual_direction)
    
    # Correlation
    correlation = np.corrcoef(pred, target)[0, 1]
    
    # Information Coefficient (IC) - key metric in finance
    ic = correlation
    
    # Sharpe-like ratio (mean return / std of returns for predicted top quantile)
    top_quantile = np.percentile(pred, 80)
    top_mask = pred >= top_quantile
    if top_mask.sum() > 0:
        top_actual_returns = target[top_mask]
        sharpe_like = top_actual_returns.mean() / (top_actual_returns.std() + 1e-8)
    else:
        sharpe_like = 0.0
    
    print(f"\n{horizon} Returns:")
    print(f"  MSE:                {mse:.6f}")
    print(f"  RMSE:               {rmse:.6f}")
    print(f"  MAE:                {mae:.6f}")
    print(f"  Direction Accuracy: {direction_accuracy:.2%}")
    print(f"  Correlation (IC):   {ic:.4f}")
    print(f"  Sharpe-like (top 20%): {sharpe_like:.4f}")
    print(f"  Mean Prediction:    {pred.mean():.6f}")
    print(f"  Mean Actual:        {target.mean():.6f}")
    print(f"  Mean Variance:      {var.mean():.6f}")

# ============================================================================
# PER-TICKER PERFORMANCE
# ============================================================================
print("\n" + "="*60)
print("PER-TICKER PERFORMANCE (1-day returns)")
print("="*60)

ticker_metrics = []
for ticker in sorted(TICKERS):
    ticker_mask = tickers_test == ticker
    if ticker_mask.sum() == 0:
        continue
    
    pred = all_predictions[0][ticker_mask]  # 1-day predictions
    target = all_targets[0][ticker_mask]
    
    mse = np.mean((pred - target) ** 2)
    mae = np.mean(np.abs(pred - target))
    ic = np.corrcoef(pred, target)[0, 1] if len(pred) > 1 else 0.0
    
    ticker_metrics.append({
        'ticker': ticker,
        'samples': ticker_mask.sum(),
        'MSE': mse,
        'MAE': mae,
        'IC': ic
    })

ticker_df = pd.DataFrame(ticker_metrics).sort_values('IC', ascending=False)
print(ticker_df.to_string(index=False))

# ============================================================================
# SAVE RESULTS
# ============================================================================
print("\n" + "="*60)
print("SAVING RESULTS")
print("="*60)

# Save predictions
results_df = pd.DataFrame({
    'date': dates_test,
    'ticker': tickers_test,
    'actual_1d': all_targets[0],
    'pred_1d': all_predictions[0],
    'var_1d': all_variances[0],
    'actual_7d': all_targets[1],
    'pred_7d': all_predictions[1],
    'var_7d': all_variances[1],
    'actual_30d': all_targets[2],
    'pred_30d': all_predictions[2],
    'var_30d': all_variances[2],
})
results_df.to_csv('test_predictions.csv', index=False)
print("  ✓ Saved test_predictions.csv")

# Save per-ticker metrics
ticker_df.to_csv('test_per_ticker_metrics.csv', index=False)
print("  ✓ Saved test_per_ticker_metrics.csv")

# Save summary metrics
summary = {
    'test_loss': test_loss,
    'val_loss': metadata['best_val_loss'],
    'test_samples': len(X_test),
    'date_range': f"{dates_test.min()} to {dates_test.max()}",
}

for i, horizon in enumerate(horizons):
    pred = all_predictions[i]
    target = all_targets[i]
    summary[f'{horizon}_mse'] = np.mean((pred - target) ** 2)
    summary[f'{horizon}_mae'] = np.mean(np.abs(pred - target))
    summary[f'{horizon}_ic'] = np.corrcoef(pred, target)[0, 1]
    summary[f'{horizon}_direction_acc'] = np.mean(np.sign(pred) == np.sign(target))

with open('test_summary.json', 'w') as f:
    json.dump(summary, f, indent=2, default=str)
print("  ✓ Saved test_summary.json")

# # ============================================================================
# # VISUALIZATION
# # ============================================================================
# print("\n" + "="*60)
# print("CREATING VISUALIZATIONS")
# print("="*60)

# # Create figure with subplots for each horizon
# fig, axes = plt.subplots(1, 3, figsize=(18, 5))

# for i, (ax, horizon) in enumerate(zip(axes, horizons)):
#     pred = all_predictions[i]
#     target = all_targets[i]
    
#     # Scatter plot
#     ax.scatter(target, pred, alpha=0.3, s=10)
    
#     # Perfect prediction line
#     min_val = min(target.min(), pred.min())
#     max_val = max(target.max(), pred.max())
#     ax.plot([min_val, max_val], [min_val, max_val], 'r--', linewidth=2, label='Perfect Prediction')
    
#     # Labels and title
#     ax.set_xlabel('Actual Returns', fontsize=12)
#     ax.set_ylabel('Predicted Returns', fontsize=12)
#     ax.set_title(f'{horizon} Returns\nIC={np.corrcoef(pred, target)[0, 1]:.4f}', fontsize=14)
#     ax.legend()
#     ax.grid(True, alpha=0.3)

# plt.tight_layout()
# plt.savefig('test_predictions_scatter.png', dpi=150, bbox_inches='tight')
# print("  ✓ Saved test_predictions_scatter.png")
# plt.close()

# # Confidence calibration plot (1-day only)
# fig, ax = plt.subplots(figsize=(10, 6))

# pred = all_predictions[0]
# target = all_targets[0]
# var = all_variances[0]
# std = np.sqrt(var)

# # Calculate prediction errors
# errors = np.abs(target - pred)

# # Bin by predicted uncertainty
# n_bins = 10
# std_bins = np.percentile(std, np.linspace(0, 100, n_bins + 1))
# bin_centers = []
# bin_actual_errors = []

# for i in range(n_bins):
#     mask = (std >= std_bins[i]) & (std < std_bins[i + 1])
#     if mask.sum() > 0:
#         bin_centers.append(std[mask].mean())
#         bin_actual_errors.append(errors[mask].mean())

# ax.scatter(bin_centers, bin_actual_errors, s=100, alpha=0.7)
# ax.plot([0, max(bin_centers)], [0, max(bin_centers)], 'r--', linewidth=2, label='Perfect Calibration')
# ax.set_xlabel('Predicted Uncertainty (Std Dev)', fontsize=12)
# ax.set_ylabel('Actual Error (MAE)', fontsize=12)
# ax.set_title('Confidence Calibration (1-day Returns)', fontsize=14)
# ax.legend()
# ax.grid(True, alpha=0.3)

# plt.tight_layout()
# plt.savefig('test_confidence_calibration.png', dpi=150, bbox_inches='tight')
# print("  ✓ Saved test_confidence_calibration.png")
# plt.close()

# print("\n" + "="*60)
# print("TEST EVALUATION COMPLETE")
# print("="*60)
# print(f"Test Loss: {test_loss:.6f}")
# print(f"1-day IC: {np.corrcoef(all_predictions[0], all_targets[0])[0, 1]:.4f}")
# print(f"7-day IC: {np.corrcoef(all_predictions[1], all_targets[1])[0, 1]:.4f}")
# print(f"30-day IC: {np.corrcoef(all_predictions[2], all_targets[2])[0, 1]:.4f}")
# print("\nFiles saved:")
# print("  - test_predictions.csv")
# print("  - test_per_ticker_metrics.csv")
# print("  - test_summary.json")
# print("  - test_predictions_scatter.png")
# print("  - test_confidence_calibration.png")
