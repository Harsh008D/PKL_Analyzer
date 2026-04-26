# KabaddiIQ

A Pro Kabaddi League analytics platform built for coaches and players. It uses machine learning to predict match outcomes and track live win probability, and wraps everything in a dashboard that's actually useful during a game.

I built this because PKL has almost no public analytics tooling — most teams still rely on gut feel and basic stats. This tries to change that.

---

## What it does

**For coaches:**
- Live win probability that updates every minute as you enter match snapshots
- Pre-match outcome prediction (which team is likely to win and by how much)
- Tactical advice based on current score, raid efficiency, and time remaining
- Player substitution recommendations filtered to your squad
- Full squad performance breakdown with radar charts

**For players:**
- Personal stats dashboard with career totals
- Performance radar across raid %, tackle %, points per match, super raids
- Points breakdown and raid efficiency charts

---

## How the ML works

There are two models:

**Random Forest (pre-match prediction)**
Trained on 5,000 synthetic matches across 12 PKL teams. Each training sample is the difference in team stats between the two sides — win rate, raid success rate, tackle rate, all-outs, super raids, etc. The ensemble (RF + Gradient Boosting) hits **82% test accuracy** with a **0.90 ROC-AUC**.

**Bidirectional LSTM (live win probability)**
Trained on 50,000 minute-by-minute match snapshots. Takes a sequence of up to 40 game states (score diff, minutes remaining, raid success rate, momentum, all-outs) and outputs a win probability. The model gets more confident as the game progresses — around 63% accurate at minute 30, 96% at minute 39.

---

## Tech stack

- **Backend:** Python, FastAPI, PyTorch, scikit-learn, Supabase
- **Frontend:** React, Vite, TailwindCSS, Recharts
- **Database:** Supabase (PostgreSQL)
- **Auth:** Supabase Auth with localStorage fallback

---

## Getting started

### Prerequisites
- Python 3.9+
- Node.js 18+
- A Supabase project (free tier works fine)

---

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Copy the env file and fill in your Supabase credentials:
```bash
cp .env.example .env
```

Start the API:
```bash
uvicorn main:app --reload
```

Runs at `http://localhost:8000`. The `/docs` endpoint gives you the full API explorer.

---

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
```

Add your Supabase URL and anon key to `.env`, then:
```bash
npm run dev
```

---

### Database setup (optional but recommended)

If you want to use Supabase as the data source instead of local CSV files:

1. Run the SQL in `backend/rls_policies.sql` in your Supabase SQL editor
2. Add `SUPABASE_JWT_SECRET` to `backend/.env` (find it in Supabase → Settings → API)
3. Run the migration:

```bash
cd backend
python migrate.py
python validate_migration.py
```

The app works without this step — it falls back to the local CSV files automatically.

---

### Regenerating the ML models

If you want to retrain from scratch:

```bash
cd backend
python generate_data.py   # creates synthetic match/player data
python preprocess.py      # cleans data, builds features, scales sequences
python train_models.py    # trains RF ensemble + BiLSTM, saves to models/
```

Training takes about 5-10 minutes on CPU.

---

## Project structure

```
backend/
  main.py              API endpoints and ML inference
  auth.py              JWT middleware for Supabase tokens
  cache.py             In-memory TTL cache (5 min players, 10 min teams)
  generate_data.py     Synthetic dataset generator
  preprocess.py        Data cleaning and feature engineering
  train_models.py      RF and LSTM training pipeline
  migrate.py           Supabase migration runner
  validate_migration.py  Post-migration data checks
  rls_policies.sql     Database schema + row-level security
  seed_data.py         Seeds teams, fixtures, league table
  models/              Trained model files (not in git)
  data/                Raw and processed datasets (not in git)

frontend/
  src/
    pages/
      Login.jsx          Login with role selection
      CoachDashboard.jsx  Full coach analytics suite
      PlayerDashboard.jsx  Player personal stats
    components/
      Layout.jsx
      ProtectedRoute.jsx
    hooks/
      useAuth.js
      useFixturesRealtime.js
    lib/
      supabase.js
```

---

## Login credentials

Credentials are in `frontend/src/data/player_credentials.json` and `coach_credentials.json`.

Coach example: `coach_patnapirates@prokl.com` / `coach123`

Player example: `pardeep.narwal@prokl.com` / `pardeep123`

---

## Known limitations

- Training data is synthetic. The models learn real patterns but aren't trained on actual PKL match data.
- The LSTM's stored "100% accuracy" is misleading — it's because the final score is in the training sequence. Real-world utility is the live probability curve during a match, which is genuinely useful from minute 25 onwards.
- Real-time fixtures need live data being written to the Supabase fixtures table to actually update.
