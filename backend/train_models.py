"""
Trains both ML models from the preprocessed data.

Run after preprocess.py:
    python train_models.py

Models saved to backend/models/:
  rf_model.pkl           Random Forest + GBM ensemble (pre-match prediction)
  rf_feature_names.pkl   Feature names for the RF model
  lstm_model.pt          Bidirectional LSTM (live win probability)
  scaler.pkl             StandardScaler for LSTM inference
"""

import os
import sys
import pickle
import numpy as np
import pandas as pd

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
PROC_DIR  = os.path.join(BASE_DIR, "data", "processed")
MODEL_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)


# --- Random Forest ---
def train_random_forest():
    print("\n" + "="*60)
    print("  TRAINING RANDOM FOREST — Pre-Match Outcome Predictor")
    print("="*60)

    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier, VotingClassifier
    from sklearn.model_selection import StratifiedKFold, cross_val_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline
    from sklearn.metrics import classification_report, confusion_matrix

    rf_feat_path = os.path.join(PROC_DIR, "rf_features.csv")
    if not os.path.exists(rf_feat_path):
        print(f"  ✗ rf_features.csv not found. Run preprocess.py first.")
        sys.exit(1)

    df = pd.read_csv(rf_feat_path)
    feat_cols = [c for c in df.columns if c != "label"]
    X = df[feat_cols].values.astype(np.float32)
    y = df["label"].values.astype(int)

    print(f"  Training samples : {len(X):,}")
    print(f"  Features         : {len(feat_cols)}")
    print(f"  Class balance    : {y.mean():.2%} team1 wins")

    # ── Train/test split ──────────────────────────────────────────────────────
    from sklearn.model_selection import train_test_split
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.15, random_state=42, stratify=y
    )

    # ── Ensemble: RF + GBM voting classifier ─────────────────────────────────
    rf = RandomForestClassifier(
        n_estimators=500,
        max_depth=10,
        min_samples_leaf=2,
        max_features="sqrt",
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    gbm = GradientBoostingClassifier(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    )
    ensemble = VotingClassifier(
        estimators=[("rf", rf), ("gbm", gbm)],
        voting="soft",
        n_jobs=-1,
    )

    print("  Fitting ensemble (RF + GBM)...")
    ensemble.fit(X_tr, y_tr)

    # ── Evaluation ────────────────────────────────────────────────────────────
    y_pred = ensemble.predict(X_te)
    test_acc = (y_pred == y_te).mean()
    print(f"\n  Test Accuracy    : {test_acc:.4f}  ({test_acc*100:.1f}%)")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(ensemble, X, y, cv=cv, scoring="accuracy", n_jobs=-1)
    print(f"  5-Fold CV Acc    : {cv_scores.mean():.4f} ± {cv_scores.std():.4f}")

    print("\n  Classification Report:")
    print(classification_report(y_te, y_pred, target_names=["Team2 Wins", "Team1 Wins"]))

    # ── Feature importance (from RF component) ────────────────────────────────
    rf_fitted = ensemble.estimators_[0]
    importances = sorted(zip(feat_cols, rf_fitted.feature_importances_), key=lambda x: -x[1])
    print("  Top-10 Features:")
    for feat, imp in importances[:10]:
        bar = "█" * int(imp * 200)
        print(f"    {feat:<45} {imp:.4f}  {bar}")

    # ── Save ──────────────────────────────────────────────────────────────────
    rf_path   = os.path.join(MODEL_DIR, "rf_model.pkl")
    feat_path = os.path.join(MODEL_DIR, "rf_feature_names.pkl")
    with open(rf_path, "wb") as f:
        pickle.dump(ensemble, f)
    with open(feat_path, "wb") as f:
        pickle.dump(feat_cols, f)

    print(f"\n  ✓ Saved → {rf_path}")
    print(f"  ✓ Saved → {feat_path}")
    return ensemble, feat_cols, test_acc


# --- LSTM ---
def train_lstm():
    print("\n" + "="*60)
    print("  TRAINING LSTM — Live In-Game Win Probability")
    print("="*60)

    try:
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, TensorDataset
    except ImportError:
        print("  ✗ PyTorch not installed.")
        sys.exit(1)

    # ── Load preprocessed sequences ───────────────────────────────────────────
    seq_path   = os.path.join(PROC_DIR, "lstm_sequences.npy")
    label_path = os.path.join(PROC_DIR, "lstm_labels.npy")
    scaler_path = os.path.join(PROC_DIR, "lstm_scaler_params.pkl")

    for p in [seq_path, label_path, scaler_path]:
        if not os.path.exists(p):
            print(f"  ✗ {p} not found. Run preprocess.py first.")
            sys.exit(1)

    X = np.load(seq_path)    # (N, 40, 5)
    y = np.load(label_path)  # (N,)
    with open(scaler_path, "rb") as f:
        scaler = pickle.load(f)

    SEQ_LEN   = X.shape[1]
    INPUT_DIM = X.shape[2]

    print(f"  Sequences shape  : {X.shape}")
    print(f"  Label balance    : {y.mean():.2%} team1 wins")

    # ── Train / val / test split ──────────────────────────────────────────────
    n = len(X)
    idx = np.random.default_rng(42).permutation(n)
    tr_end  = int(0.75 * n)
    val_end = int(0.90 * n)

    X_tr,  y_tr  = X[idx[:tr_end]],   y[idx[:tr_end]]
    X_val, y_val = X[idx[tr_end:val_end]], y[idx[tr_end:val_end]]
    X_te,  y_te  = X[idx[val_end:]], y[idx[val_end:]]

    print(f"  Train: {len(X_tr):,}  Val: {len(X_val):,}  Test: {len(X_te):,}")

    HIDDEN_DIM = 128
    NUM_LAYERS = 3
    EPOCHS     = 50
    BATCH_SIZE = 256
    LR         = 5e-4
    DROPOUT    = 0.35

    tr_ds  = TensorDataset(torch.tensor(X_tr),  torch.tensor(y_tr))
    val_ds = TensorDataset(torch.tensor(X_val), torch.tensor(y_val))
    te_ds  = TensorDataset(torch.tensor(X_te),  torch.tensor(y_te))
    tr_dl  = DataLoader(tr_ds,  batch_size=BATCH_SIZE, shuffle=True,  num_workers=0)
    val_dl = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)
    te_dl  = DataLoader(te_ds,  batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    # ── Model: Bidirectional LSTM + attention ─────────────────────────────────
    class KabaddiLSTM(nn.Module):
        def __init__(self, input_dim, hidden_dim, num_layers, dropout):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size=input_dim,
                hidden_size=hidden_dim,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout,
                bidirectional=True,
            )
            # Attention over time steps
            self.attn = nn.Linear(hidden_dim * 2, 1)
            self.head = nn.Sequential(
                nn.Linear(hidden_dim * 2, 64),
                nn.ReLU(),
                nn.Dropout(dropout * 0.6),
                nn.Linear(64, 32),
                nn.ReLU(),
                nn.Linear(32, 1),
                nn.Sigmoid(),
            )

        def forward(self, x):
            out, _ = self.lstm(x)                    # (B, T, 2H)
            attn_w = torch.softmax(self.attn(out), dim=1)  # (B, T, 1)
            ctx    = (attn_w * out).sum(dim=1)       # (B, 2H)
            return self.head(ctx).squeeze(1)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"  Device: {device}")

    model   = KabaddiLSTM(INPUT_DIM, HIDDEN_DIM, NUM_LAYERS, DROPOUT).to(device)
    opt     = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    loss_fn = nn.BCELoss()
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS)

    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"  Model parameters : {n_params:,}")

    # ── Training loop ─────────────────────────────────────────────────────────
    best_val_acc = 0.0
    best_state   = None
    patience     = 10
    no_improve   = 0

    print(f"\n  {'Epoch':>5}  {'Train Loss':>10}  {'Val Acc':>8}  {'Best':>6}")
    print("  " + "-"*40)

    for epoch in range(1, EPOCHS + 1):
        model.train()
        tr_loss = 0.0
        for xb, yb in tr_dl:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tr_loss += loss.item()

        model.eval()
        correct, total = 0, 0
        with torch.no_grad():
            for xb, yb in val_dl:
                xb, yb = xb.to(device), yb.to(device)
                pred = model(xb)
                correct += ((pred > 0.5).float() == yb).sum().item()
                total   += len(yb)
        val_acc = correct / total
        scheduler.step()

        is_best = val_acc > best_val_acc
        if is_best:
            best_val_acc = val_acc
            best_state   = {k: v.clone() for k, v in model.state_dict().items()}
            no_improve   = 0
        else:
            no_improve += 1

        if epoch % 5 == 0 or epoch == 1 or is_best:
            marker = " ◄ best" if is_best else ""
            print(f"  {epoch:>5}  {tr_loss/len(tr_dl):>10.4f}  {val_acc:>8.4f}{marker}")

        if no_improve >= patience:
            print(f"  Early stopping at epoch {epoch} (no improvement for {patience} epochs)")
            break

    # ── Test set evaluation ───────────────────────────────────────────────────
    model.load_state_dict(best_state)
    model.eval()
    all_preds, all_labels = [], []
    with torch.no_grad():
        for xb, yb in te_dl:
            xb = xb.to(device)
            pred = model(xb)
            all_preds.extend(pred.cpu().numpy())
            all_labels.extend(yb.numpy())

    all_preds  = np.array(all_preds)
    all_labels = np.array(all_labels)
    test_acc   = ((all_preds > 0.5).astype(int) == all_labels.astype(int)).mean()

    print(f"\n  Best Val Accuracy : {best_val_acc:.4f}  ({best_val_acc*100:.1f}%)")
    print(f"  Test Accuracy     : {test_acc:.4f}  ({test_acc*100:.1f}%)")

    # Calibration check: mean predicted prob vs actual win rate
    for threshold, label in [(0.3, "Low conf"), (0.5, "Mid conf"), (0.7, "High conf")]:
        mask = all_preds > threshold
        if mask.sum() > 0:
            actual_wr = all_labels[mask].mean()
            print(f"  Calibration [{label} pred>{threshold:.1f}]: "
                  f"predicted={all_preds[mask].mean():.3f}  actual={actual_wr:.3f}")

    # ── Save ──────────────────────────────────────────────────────────────────
    lstm_path   = os.path.join(MODEL_DIR, "lstm_model.pt")
    scaler_out  = os.path.join(MODEL_DIR, "scaler.pkl")

    torch.save({
        "model_state": best_state,
        "input_dim":   INPUT_DIM,
        "hidden_dim":  HIDDEN_DIM,
        "num_layers":  NUM_LAYERS,
        "seq_len":     SEQ_LEN,
        "bidirectional": True,
        "val_accuracy":  best_val_acc,
        "test_accuracy": test_acc,
    }, lstm_path)

    with open(scaler_out, "wb") as f:
        pickle.dump(scaler, f)

    print(f"\n  ✓ Saved → {lstm_path}")
    print(f"  ✓ Saved → {scaler_out}")
    return model, best_val_acc, test_acc


# --- Entry point ---
if __name__ == "__main__":
    print("\nKabaddiIQ — Training models...\n")

    _, _, rf_acc  = train_random_forest()
    _, lstm_val, lstm_test = train_lstm()

    print("\n--- Done ---")
    print(f"RF  Test Accuracy  : {rf_acc*100:.1f}%")
    print(f"LSTM Val Accuracy  : {lstm_val*100:.1f}%")
    print(f"LSTM Test Accuracy : {lstm_test*100:.1f}%")
    print("Models saved to backend/models/\n")
