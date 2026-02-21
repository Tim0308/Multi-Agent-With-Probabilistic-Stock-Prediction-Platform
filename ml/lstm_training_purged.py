"""
LSTM Training Script for Multi-Head Probabilistic Stock Return Prediction

This script trains a multi-head LSTM model with ticker embeddings to predict
probabilistic distributions over future stock returns (1d, 7d, 14d, 30d horizons).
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
from azure.storage.blob import BlobServiceClient

warnings.filterwarnings('ignore')

# Fix CUDA stream capture issues
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'max_split_size_mb:512'
os.environ['CUDA_LAUNCH_BLOCKING'] = '1'

# ============================================================================
# HYPERPARAMETERS (Global Configuration)
# ============================================================================
LOOKBACK_WINDOW = 60        # Number of timesteps for LSTM input
HIDDEN_SIZE = 32            # LSTM hidden units (reduced from 64 - still overfitting)
NUM_LAYERS = 1              # Number of LSTM layers 
TICKER_EMB_DIM = 8          # Ticker embedding dimension 
DROPOUT = 0.5               # Dropout rate (increased from 0.3 for more regularization)

LEARNING_RATE = 0.0005      # Adam learning rate
WEIGHT_DECAY = 5e-4         # L2 regularization (increased from 1e-4)
BATCH_SIZE = 64             # Training batch size
NUM_EPOCHS = 20             # Maximum training epochs
PATIENCE = 5                 # Early stopping patience

TRAIN_END_DATE = '2024-09-01'  # End of training data (data before this date)
K_FOLDS = 5                 # Number of folds for cross-validation
EMBARGO_PCT = 0.01          # Embargo percentage (1% of training data between folds)
NUM_WORKERS = 4             # DataLoader workers (set to 0 if issues)

SEED = 42                   # Random seed for reproducibility

# Set random seeds
torch.manual_seed(SEED)
np.random.seed(SEED)

# GPU setup with CUDA stream capture fix
if torch.cuda.is_available():
    device = torch.device('cuda')
    # Disable cudnn benchmark to avoid stream capture issues
    torch.backends.cudnn.enabled = False
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    # Clear CUDA cache
    torch.cuda.empty_cache()
    # Synchronize to ensure CUDA is properly initialized
    torch.cuda.synchronize()
    print(f"Using GPU: {torch.cuda.get_device_name(0)}")
else:
    device = torch.device('cpu')
    print("Using CPU")

# ============================================================================
# LOAD AND PREPARE DATA
# ============================================================================
print("="*60)
print("LSTM TRAINING PIPELINE")
print("="*60)

# Load from Azure Blob Storage
print("\nLoading from Azure Blob Storage...")
connection_string = "DefaultEndpointsProtocol=https;AccountName=lstmmodel;AccountKey=DAMRKceC/cnL6Fkp8MNtOpd3btmKP3U8M+5xnc/vBhpI63soYa66fjGniGcp/s97SnpJC4mbPqJa+AStMtrevA==;EndpointSuffix=core.windows.net"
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
# CREATE SEQUENCES
# ============================================================================
print("\nCreating sequences...")

# Create ticker-to-id mapping
ticker_to_id = {ticker: i for i, ticker in enumerate(TICKERS)}

X_all, y_all, ticker_ids_all, dates_all = [], [], [], []

for ticker in tqdm(TICKERS, desc="Building sequences"):
    df_ticker = df_processed[df_processed['ticker'] == ticker].sort_values('date').reset_index(drop=True)
    
    # Create sliding windows
    for i in range(len(df_ticker) - LOOKBACK_WINDOW):
        # Extract sequence of features (60 timesteps)
        seq_features = df_ticker.iloc[i:i+LOOKBACK_WINDOW][feature_cols]
        
        # Extract targets at end of sequence
        seq_targets = df_ticker.iloc[i+LOOKBACK_WINDOW][target_cols]
        
        # Skip if any NaN in sequence or targets
        if seq_features.isna().any().any() or seq_targets.isna().any():
            continue
        
        # Convert to numpy arrays after NaN check
        seq_features = seq_features.values
        seq_targets = seq_targets.values
        
        X_all.append(seq_features)
        y_all.append(seq_targets)
        ticker_ids_all.append(ticker_to_id[ticker])
        dates_all.append(df_ticker.iloc[i+LOOKBACK_WINDOW]['date'])

# Convert to arrays
X = np.array(X_all, dtype=np.float32)
y = np.array(y_all, dtype=np.float32)
ticker_ids = np.array(ticker_ids_all, dtype=np.int64)
dates = pd.to_datetime(dates_all)

print(f"  Total sequences: {len(X):,}")
print(f"  X shape: {X.shape} (num_sequences, lookback, num_features)")
print(f"  y shape: {y.shape} (num_sequences, num_targets)")

# Data distribution check
print(f"\n  Data Distribution:")
print(f"  Features - mean: {X.mean():.4f}, std: {X.std():.4f}, min: {X.min():.4f}, max: {X.max():.4f}")
print(f"  Targets  - mean: {y.mean():.4f}, std: {y.std():.4f}, min: {y.min():.4f}, max: {y.max():.4f}")
print(f"  Date range: {dates.min()} to {dates.max()}")

# ============================================================================
# PURGED K-FOLD CROSS VALIDATION
# ============================================================================
class PurgedKFold:
    """
    Purged K-Fold cross-validation for time series with overlapping labels.
    
    Prevents data leakage by:
    1. Purging training samples whose labels overlap with test period
    2. Adding embargo period after test fold to prevent lookahead bias
    """
    def __init__(self, n_splits=5, embargo_pct=0.01):
        self.n_splits = n_splits
        self.embargo_pct = embargo_pct
    
    def split(self, X, y, dates):
        """
        Generate purged k-fold splits.
        
        Args:
            X: Features array
            y: Targets array  
            dates: Datetime array for each sample
            
        Yields:
            train_idx, test_idx for each fold
        """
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
            # For stock prediction, if we predict 30d returns, we need to purge
            # samples within 30 days BEFORE the test fold
            max_horizon_days = 30  # Maximum prediction horizon
            
            test_start_date = dates[test_idx[0]]
            test_end_date = dates[test_idx[-1]]
            
            # Purge window: 30 days before test start
            purge_start = test_start_date - pd.Timedelta(days=max_horizon_days)
            
            # Train indices with purging
            # Use data BEFORE purge window and AFTER embargo
            before_test_mask = dates[sorted_idx[:test_start]] < purge_start
            train_before = sorted_idx[:test_start][before_test_mask]
            
            after_test = sorted_idx[embargo_end:] if embargo_end < n_samples else np.array([], dtype=int)
            
            # Combine training indices
            if len(after_test) > 0:
                train_idx = np.concatenate([train_before, after_test])
            else:
                train_idx = train_before
            
            yield train_idx, test_idx

print("\nSetting up Purged K-Fold Cross-Validation...")
print(f"  K-Folds: {K_FOLDS}")
print(f"  Embargo: {EMBARGO_PCT*100:.1f}% of data")
print(f"  Max horizon for purging: 30 days")

# ============================================================================
# TRAIN/VAL SPLIT (Changed to K-Fold CV)
# ============================================================================
print("\nPreparing data for cross-validation...")
print("\nPreparing data for cross-validation...")
train_end_date = pd.Timestamp(TRAIN_END_DATE, tz='UTC')
if dates.tz is None:
    dates = dates.tz_localize('UTC')

# Filter to training period only (data before TRAIN_END_DATE)
train_mask = dates < train_end_date

X_train_all = X[train_mask]
y_train_all = y[train_mask]
ticker_ids_train_all = ticker_ids[train_mask]
dates_train_all = dates[train_mask]

print(f"  Total sequences (before {TRAIN_END_DATE}): {len(X_train_all):,}")

# Initialize k-fold splitter
kfold = PurgedKFold(n_splits=K_FOLDS, embargo_pct=EMBARGO_PCT)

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
        
        # Add dropout layer to be used in forward pass
        self.dropout = nn.Dropout(dropout)
        
        # Create one prediction head per target (dynamically based on target_cols)
        # Each head outputs [mean, log_variance] for Gaussian NLL
        num_targets = 4  # Will be replaced by len(target_cols) in future update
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
        
        # Apply dropout after LSTM 
        last_hidden = self.dropout(last_hidden)
        
        outputs = [head(last_hidden) for head in self.heads]
        
        return outputs

model = MultiHeadProbabilisticLSTM(
    num_tickers=len(TICKERS),
    ticker_emb_dim=TICKER_EMB_DIM,
    num_features=len(feature_cols),
    hidden_size=HIDDEN_SIZE,
    num_layers=NUM_LAYERS,
    dropout=DROPOUT
).to(device)

print("\n" + "="*60)
print("MODEL ARCHITECTURE")
print("="*60)
total_params = sum(p.numel() for p in model.parameters())
trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
print(f"Total parameters: {total_params:,}")
print(f"Trainable parameters: {trainable_params:,}")
print(f"Tickers: {len(TICKERS)}")
print(f"Features: {len(feature_cols)}")
print(f"Ticker embedding: {len(TICKERS)} x {TICKER_EMB_DIM} = {len(TICKERS) * TICKER_EMB_DIM}")
print(f"\nParameter breakdown:")
print(f"  Ticker embeddings: {len(TICKERS) * TICKER_EMB_DIM:,}")
lstm_params = sum(p.numel() for name, p in model.named_parameters() if 'lstm' in name)
print(f"  LSTM layers: {lstm_params:,}")
head_params = sum(p.numel() for name, p in model.named_parameters() if 'head' in name)
print(f"  Prediction heads: {head_params:,}")

# ============================================================================
# LOSS FUNCTION
# ============================================================================
def gaussian_nll_loss(outputs, targets):
    total_loss = 0
    for i, output in enumerate(outputs):
        mean = output[:, 0]
        log_var = output[:, 1]
        target = targets[:, i]
        
        # Clamp log_var to prevent extreme variance predictions
        log_var = torch.clamp(log_var, min=-5, max=5)
        
        loss = 0.5 * (log_var + torch.exp(-log_var) * (target - mean) ** 2)
        total_loss += loss.mean()
    return total_loss

# ============================================================================
# TRAINING SETUP
# ============================================================================
optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=3)

# ============================================================================
# K-FOLD CROSS VALIDATION TRAINING LOOP
# ============================================================================
print("\n" + "="*60)
print("K-FOLD CROSS VALIDATION TRAINING")
print("="*60)

fold_results = []
all_fold_histories = []

for fold_idx, (train_idx, val_idx) in enumerate(kfold.split(X_train_all, y_train_all, dates_train_all)):
    print(f"\n{'='*60}")
    print(f"FOLD {fold_idx + 1}/{K_FOLDS}")
    print(f"{'='*60}")
    
    # Get fold data
    X_train_fold = X_train_all[train_idx]
    y_train_fold = y_train_all[train_idx]
    ticker_ids_train_fold = ticker_ids_train_all[train_idx]
    
    X_val_fold = X_train_all[val_idx]
    y_val_fold = y_train_all[val_idx]
    ticker_ids_val_fold = ticker_ids_train_all[val_idx]
    
    print(f"  Train samples: {len(X_train_fold):,}")
    print(f"  Validation samples: {len(X_val_fold):,}")
    print(f"  Purge + embargo removed: {len(X_train_all) - len(X_train_fold) - len(X_val_fold):,} samples")
    
    # Check distribution
    print(f"\n  Distribution:")
    print(f"  Train - features: mean={X_train_fold.mean():.4f}, std={X_train_fold.std():.4f}")
    print(f"  Val   - features: mean={X_val_fold.mean():.4f}, std={X_val_fold.std():.4f}")
    print(f"  Train - targets: mean={y_train_fold.mean():.4f}, std={y_train_fold.std():.4f}")
    print(f"  Val   - targets: mean={y_val_fold.mean():.4f}, std={y_val_fold.std():.4f}")
    
    # Create datasets and loaders
    train_dataset = StockSequenceDataset(X_train_fold, y_train_fold, ticker_ids_train_fold)
    val_dataset = StockSequenceDataset(X_val_fold, y_val_fold, ticker_ids_val_fold)
    
    pin_memory = (device.type == 'cuda')
    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True,
                             num_workers=NUM_WORKERS, pin_memory=pin_memory)
    val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False,
                           num_workers=NUM_WORKERS, pin_memory=pin_memory)
    
    # Reinitialize model for each fold
    model = MultiHeadProbabilisticLSTM(
        num_tickers=len(TICKERS),
        ticker_emb_dim=TICKER_EMB_DIM,
        num_features=len(feature_cols),
        hidden_size=HIDDEN_SIZE,
        num_layers=NUM_LAYERS,
        dropout=DROPOUT
    ).to(device)
    
    # Reinitialize optimizer and scheduler
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=3)
    
    # Training history for this fold
    fold_history = {'train_loss': [], 'val_loss': []}
    best_val_loss = float('inf')
    patience_counter = 0
    
    print(f"\n  Training fold {fold_idx + 1}...")
    
    for epoch in range(NUM_EPOCHS):
        # Training
        model.train()
        train_loss = 0
        for X_batch, y_batch, ticker_ids_batch in train_loader:
            X_batch = X_batch.to(device)
            y_batch = y_batch.to(device)
            ticker_ids_batch = ticker_ids_batch.to(device)
            
            outputs = model(X_batch, ticker_ids_batch)
            loss = gaussian_nll_loss(outputs, y_batch)
            
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            
            train_loss += loss.item()
        
        train_loss /= len(train_loader)
        
        # Validation
        model.eval()
        val_loss = 0
        with torch.no_grad():
            for X_batch, y_batch, ticker_ids_batch in val_loader:
                X_batch = X_batch.to(device)
                y_batch = y_batch.to(device)
                ticker_ids_batch = ticker_ids_batch.to(device)
                
                outputs = model(X_batch, ticker_ids_batch)
                loss = gaussian_nll_loss(outputs, y_batch)
                
                val_loss += loss.item()
        
        val_loss /= len(val_loader)
        
        scheduler.step(val_loss)
        
        fold_history['train_loss'].append(train_loss)
        fold_history['val_loss'].append(val_loss)
        
        if (epoch + 1) % 5 == 0 or epoch == 0:  # Print every 5 epochs
            print(f"    Epoch {epoch+1}/{NUM_EPOCHS} | Train: {train_loss:.6f} | Val: {val_loss:.6f}")
        
        # Memory management
        if device.type == 'cuda':
            torch.cuda.empty_cache()
        gc.collect()
        
        # Early stopping
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0
            # Save best model for this fold
            torch.save(model.state_dict(), f'fold_{fold_idx}_best_model.pth')
        else:
            patience_counter += 1
            if patience_counter >= PATIENCE:
                print(f"    Early stopping at epoch {epoch+1}")
                break
    
    # Record fold results
    fold_results.append({
        'fold': fold_idx + 1,
        'best_val_loss': best_val_loss,
        'final_epoch': epoch + 1,
        'train_size': len(X_train_fold),
        'val_size': len(X_val_fold)
    })
    all_fold_histories.append(fold_history)
    
    print(f"\n  Fold {fold_idx + 1} complete - Best val loss: {best_val_loss:.6f}")
    
    # Cleanup
    del train_dataset, val_dataset, train_loader, val_loader
    del X_train_fold, y_train_fold, X_val_fold, y_val_fold
    if device.type == 'cuda':
        torch.cuda.empty_cache()
    gc.collect()

# ============================================================================
# CROSS VALIDATION RESULTS
# ============================================================================
print("\n" + "="*60)
print("CROSS VALIDATION RESULTS")
print("="*60)

cv_results_df = pd.DataFrame(fold_results)
print(cv_results_df.to_string(index=False))

mean_val_loss = cv_results_df['best_val_loss'].mean()
std_val_loss = cv_results_df['best_val_loss'].std()
print(f"\nMean validation loss: {mean_val_loss:.6f} ± {std_val_loss:.6f}")
print(f"Best fold: Fold {cv_results_df.loc[cv_results_df['best_val_loss'].idxmin(), 'fold']:.0f} ({cv_results_df['best_val_loss'].min():.6f})")

# Select best fold model
best_fold_idx = int(cv_results_df['best_val_loss'].idxmin())
print(f"\nUsing model from Fold {best_fold_idx + 1} as final model")

# Load best fold model
model.load_state_dict(torch.load(f'fold_{best_fold_idx}_best_model.pth'))

# Save as final best model
torch.save(model.state_dict(), 'best_lstm_model_purged.pth')
print(f"  ✓ Saved best model from Fold {best_fold_idx + 1}")

# ============================================================================
# SAVE ARTIFACTS
# ============================================================================
print("\n" + "="*60)
print("SAVING ARTIFACTS")
print("="*60)

# Save final model (already saved above)
torch.save(model.state_dict(), 'final_lstm_model_purged.pth')
print("  ✓ Saved final_lstm_model.pth")

# Save ticker mapping
with open('ticker_to_id_purged.pkl', 'wb') as f:
    pickle.dump(ticker_to_id, f)
print("  ✓ Saved ticker_to_id.pkl")

# Save learned ticker embeddings for visualization
ticker_embeddings = model.ticker_embedding.weight.detach().cpu().numpy()

# Save embeddings as numpy array
np.save('ticker_embeddings_purged.npy', ticker_embeddings)
print(f"  ✓ Saved ticker_embeddings.npy (shape: {ticker_embeddings.shape})")

# Save embeddings with ticker names for easier visualization
embeddings_df = pd.DataFrame(
    ticker_embeddings,
    index=TICKERS,
    columns=[f'emb_{i}' for i in range(TICKER_EMB_DIM)]
)
embeddings_df.to_csv('ticker_embeddings_purged.csv')
print("  ✓ Saved ticker_embeddings.csv (with ticker names)")

# Save cross-validation results
cv_results_df.to_csv('cv_results_purged.csv', index=False)
print("  ✓ Saved cv_results.csv")

# Save all fold histories
for fold_idx, fold_history in enumerate(all_fold_histories):
    fold_history_df = pd.DataFrame(fold_history)
    fold_history_df.to_csv(f'fold_{fold_idx}_history.csv', index=False)
print(f"  ✓ Saved {len(all_fold_histories)} fold training histories")

# Save metadata
metadata = {
    'lookback_window': LOOKBACK_WINDOW,
    'hidden_size': HIDDEN_SIZE,
    'num_layers': NUM_LAYERS,
    'ticker_emb_dim': TICKER_EMB_DIM,
    'num_tickers': len(TICKERS),
    'num_features': len(feature_cols),
    'feature_cols': feature_cols,
    'target_cols': target_cols,
    'best_fold': int(best_fold_idx + 1),
    'mean_cv_loss': float(mean_val_loss),
    'std_cv_loss': float(std_val_loss),
    'k_folds': K_FOLDS,
    'embargo_pct': EMBARGO_PCT,
    'train_end_date': TRAIN_END_DATE
}

with open('model_metadata_purged.pkl', 'wb') as f:
    pickle.dump(metadata, f)
print("  ✓ Saved model_metadata.pkl")

print("\n" + "="*60)
print("UPLOADING INFERENCE ARTIFACTS TO AZURE")
print("="*60)

# Get models container client
models_container = blob_service_client.get_container_client("models")

# Upload best model weights
with open('best_lstm_model_purged.pth', 'rb') as f:
    models_container.upload_blob(name='best_lstm_model_purged.pth', data=f, overwrite=True)
print("  ✓ Uploaded best_lstm_model.pth")

# Upload model metadata
with open('model_metadata_purged.pkl', 'rb') as f:
    models_container.upload_blob(name='model_metadata_purged.pkl', data=f, overwrite=True)
print("  ✓ Uploaded model_metadata.pkl")

# Upload ticker mapping
with open('ticker_to_id_purged.pkl', 'rb') as f:
    models_container.upload_blob(name='ticker_to_id_purged.pkl', data=f, overwrite=True)
print("  ✓ Uploaded ticker_to_id.pkl")

# Upload ticker embeddings (numpy array)
with open('ticker_embeddings_purged.npy', 'rb') as f:
    models_container.upload_blob(name='ticker_embeddings_purged.npy', data=f, overwrite=True)
print("  ✓ Uploaded ticker_embeddings.npy")

# Upload ticker embeddings (CSV with names)
with open('ticker_embeddings_purged.csv', 'rb') as f:
    models_container.upload_blob(name='ticker_embeddings_purged.csv', data=f, overwrite=True)
print("  ✓ Uploaded ticker_embeddings.csv")


print("\n" + "="*60)
print("TRAINING COMPLETE")
print("="*60)
print(f"Cross-validation mean loss: {mean_val_loss:.6f} ± {std_val_loss:.6f}")
print(f"Best fold: Fold {int(best_fold_idx + 1)} (loss: {cv_results_df.loc[best_fold_idx, 'best_val_loss']:.6f})")
print(f"K-folds: {K_FOLDS}, Embargo: {EMBARGO_PCT*100:.1f}%")

