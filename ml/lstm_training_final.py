"""
LSTM Final Training Script - Optimized Hyperparameters

This script trains the final LSTM model using the best hyperparameters found by Optuna.
Trains on ALL available training data (no validation split) until TRAIN_END_DATE.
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
# OPTIMAL HYPERPARAMETERS (from Optuna)
# ============================================================================
LOOKBACK_WINDOW = 90
HIDDEN_SIZE = 64
NUM_LAYERS = 1
TICKER_EMB_DIM = 12
DROPOUT = 0.11016765069763808

LEARNING_RATE = 0.0005764810670114667
WEIGHT_DECAY = 0.0001326033192269654
BATCH_SIZE = 16
NUM_EPOCHS = 50              # More epochs since we're not doing early stopping
NUM_WORKERS = 4

TRAIN_END_DATE = '2024-09-01'
SEED = 42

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
print("LSTM FINAL TRAINING - OPTIMIZED HYPERPARAMETERS")
print("="*60)
print("\nOptimal hyperparameters from Optuna:")
print(f"  lookback_window: {LOOKBACK_WINDOW}")
print(f"  hidden_size: {HIDDEN_SIZE}")
print(f"  num_layers: {NUM_LAYERS}")
print(f"  ticker_emb_dim: {TICKER_EMB_DIM}")
print(f"  learning_rate: {LEARNING_RATE:.6f}")
print(f"  weight_decay: {WEIGHT_DECAY:.6f}")
print(f"  batch_size: {BATCH_SIZE}")
print(f"  dropout: {DROPOUT:.6f}")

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
# CREATE SEQUENCES
# ============================================================================
print(f"\nCreating sequences with lookback_window={LOOKBACK_WINDOW}...")

# Create ticker-to-id mapping
ticker_to_id = {ticker: i for i, ticker in enumerate(TICKERS)}

X_all, y_all, ticker_ids_all, dates_all = [], [], [], []

for ticker in tqdm(TICKERS, desc="Building sequences"):
    df_ticker = df_processed[df_processed['ticker'] == ticker].sort_values('date').reset_index(drop=True)
    
    # Create sliding windows
    for i in range(len(df_ticker) - LOOKBACK_WINDOW):
        # Extract sequence of features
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

print(f"  Total sequences created: {len(X):,}")
print(f"  X shape: {X.shape} (num_sequences, lookback, num_features)")
print(f"  y shape: {y.shape} (num_sequences, num_targets)")

# Filter to training period (before TRAIN_END_DATE)
train_end_date = pd.Timestamp(TRAIN_END_DATE, tz='UTC')
if dates.tz is None:
    dates = dates.tz_localize('UTC')

train_mask = dates < train_end_date

X_train = X[train_mask]
y_train = y[train_mask]
ticker_ids_train = ticker_ids[train_mask]
dates_train = dates[train_mask]

print(f"\n  Training data (before {TRAIN_END_DATE}): {len(X_train):,} sequences")
print(f"  Date range: {dates_train.min()} to {dates_train.max()}")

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

# Create dataset and loader
train_dataset = StockSequenceDataset(X_train, y_train, ticker_ids_train)
train_loader = DataLoader(
    train_dataset, 
    batch_size=BATCH_SIZE, 
    shuffle=True,
    num_workers=NUM_WORKERS, 
    pin_memory=(device.type == 'cuda')
)

print(f"\n  Created DataLoader with batch_size={BATCH_SIZE}")
print(f"  Total batches per epoch: {len(train_loader):,}")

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
print(f"\nModel structure:")
print(f"  Ticker embedding: {len(TICKERS)} x {TICKER_EMB_DIM}")
print(f"  LSTM input size: {len(feature_cols) + TICKER_EMB_DIM}")
print(f"  LSTM hidden size: {HIDDEN_SIZE}")
print(f"  LSTM layers: {NUM_LAYERS}")
print(f"  Dropout: {DROPOUT:.4f}")
print(f"  Prediction heads: {len(target_cols)} (mean + log_var each)")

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
# TRAINING SETUP
# ============================================================================
optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=5)

# ============================================================================
# TRAINING LOOP
# ============================================================================
print("\n" + "="*60)
print("TRAINING ON ALL DATA")
print("="*60)
print(f"Training for {NUM_EPOCHS} epochs (no validation, no early stopping)")
print(f"Learning rate: {LEARNING_RATE:.6f}")
print(f"Weight decay: {WEIGHT_DECAY:.6f}\n")

training_history = {'epoch': [], 'train_loss': [], 'learning_rate': []}

for epoch in range(NUM_EPOCHS):
    model.train()
    train_loss = 0
    
    # Training with progress bar
    pbar = tqdm(train_loader, desc=f"Epoch {epoch+1}/{NUM_EPOCHS}")
    for X_batch, y_batch, ticker_ids_batch in pbar:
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
        pbar.set_postfix({'loss': f'{loss.item():.6f}'})
    
    train_loss /= len(train_loader)
    current_lr = optimizer.param_groups[0]['lr']
    
    # Update scheduler based on training loss (since no validation)
    scheduler.step(train_loss)
    
    # Record history
    training_history['epoch'].append(epoch + 1)
    training_history['train_loss'].append(train_loss)
    training_history['learning_rate'].append(current_lr)
    
    print(f"Epoch {epoch+1}/{NUM_EPOCHS} | Train Loss: {train_loss:.6f} | LR: {current_lr:.6f}")
    
    # Save checkpoint every 10 epochs
    if (epoch + 1) % 10 == 0:
        torch.save(model.state_dict(), f'checkpoint_epoch_{epoch+1}.pth')
        print(f"  ✓ Saved checkpoint at epoch {epoch+1}")
    
    # Memory cleanup
    if device.type == 'cuda':
        torch.cuda.empty_cache()
    gc.collect()

# ============================================================================
# SAVE FINAL MODEL AND ARTIFACTS
# ============================================================================
print("\n" + "="*60)
print("SAVING FINAL MODEL AND ARTIFACTS")
print("="*60)

# Save final model
torch.save(model.state_dict(), 'best_lstm_model_final.pth')
print("  ✓ Saved best_lstm_model_final.pth")

# Save ticker mapping
with open('ticker_to_id_final.pkl', 'wb') as f:
    pickle.dump(ticker_to_id, f)
print("  ✓ Saved ticker_to_id_final.pkl")

# Save learned ticker embeddings
ticker_embeddings = model.ticker_embedding.weight.detach().cpu().numpy()
np.save('ticker_embeddings_final.npy', ticker_embeddings)
print(f"  ✓ Saved ticker_embeddings_final.npy (shape: {ticker_embeddings.shape})")

# Save embeddings with ticker names
embeddings_df = pd.DataFrame(
    ticker_embeddings,
    index=TICKERS,
    columns=[f'emb_{i}' for i in range(TICKER_EMB_DIM)]
)
embeddings_df.to_csv('ticker_embeddings_final.csv')
print("  ✓ Saved ticker_embeddings_final.csv")

# Save training history
history_df = pd.DataFrame(training_history)
history_df.to_csv('training_history_final.csv', index=False)
print("  ✓ Saved training_history_final.csv")

# Save metadata
metadata = {
    'lookback_window': LOOKBACK_WINDOW,
    'hidden_size': HIDDEN_SIZE,
    'num_layers': NUM_LAYERS,
    'ticker_emb_dim': TICKER_EMB_DIM,
    'dropout': DROPOUT,
    'learning_rate': LEARNING_RATE,
    'weight_decay': WEIGHT_DECAY,
    'batch_size': BATCH_SIZE,
    'num_tickers': len(TICKERS),
    'num_features': len(feature_cols),
    'feature_cols': feature_cols,
    'target_cols': target_cols,
    'train_end_date': TRAIN_END_DATE,
    'training_samples': len(X_train),
    'num_epochs_trained': NUM_EPOCHS,
    'final_train_loss': float(training_history['train_loss'][-1]),
    'source': 'optuna_optimized'
}

with open('model_metadata_final.pkl', 'wb') as f:
    pickle.dump(metadata, f)
print("  ✓ Saved model_metadata_final.pkl")

# ============================================================================
# UPLOAD TO AZURE BLOB STORAGE
# ============================================================================
print("\n" + "="*60)
print("UPLOADING TO AZURE BLOB STORAGE")
print("="*60)

models_container = blob_service_client.get_container_client("models")

# Upload model weights
with open('best_lstm_model_final.pth', 'rb') as f:
    models_container.upload_blob(name='best_lstm_model_final.pth', data=f, overwrite=True)
print("  ✓ Uploaded best_lstm_model_final.pth")

# Upload metadata
with open('model_metadata_final.pkl', 'rb') as f:
    models_container.upload_blob(name='model_metadata_final.pkl', data=f, overwrite=True)
print("  ✓ Uploaded model_metadata_final.pkl")

# Upload ticker mapping
with open('ticker_to_id_final.pkl', 'rb') as f:
    models_container.upload_blob(name='ticker_to_id_final.pkl', data=f, overwrite=True)
print("  ✓ Uploaded ticker_to_id_final.pkl")

# Upload embeddings
with open('ticker_embeddings_final.npy', 'rb') as f:
    models_container.upload_blob(name='ticker_embeddings_final.npy', data=f, overwrite=True)
print("  ✓ Uploaded ticker_embeddings_final.npy")

with open('ticker_embeddings_final.csv', 'rb') as f:
    models_container.upload_blob(name='ticker_embeddings_final.csv', data=f, overwrite=True)
print("  ✓ Uploaded ticker_embeddings_final.csv")

# Upload training history
with open('training_history_final.csv', 'rb') as f:
    models_container.upload_blob(name='training_history_final.csv', data=f, overwrite=True)
print("  ✓ Uploaded training_history_final.csv")

print("\n" + "="*60)
print("TRAINING COMPLETE")
print("="*60)
print(f"Final train loss: {training_history['train_loss'][-1]:.6f}")
print(f"Total epochs trained: {NUM_EPOCHS}")
print(f"Training samples: {len(X_train):,}")
print(f"Model trained on all data before: {TRAIN_END_DATE}")
print("\nAll artifacts saved locally and uploaded to Azure Blob Storage.")
