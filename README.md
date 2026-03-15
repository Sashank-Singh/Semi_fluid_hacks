# Compute Alpha

Compute Alpha is a hackathon-grade scheduler and trading demo for GPU compute. It treats a training run like a tradable intent: estimate the full training cost, watch listed compute prices by `sku + region`, buy when the market crosses a target, fall back to a max cap near the deadline, and optionally unwind unused reserved inventory.

The current version is built as an add-on on top of the original `Semi_fluid_hacks` app and keeps the UI black, minimal, and demo-friendly.

## What is in this branch

- FastAPI backend with a local SQLite-backed scheduler
- Deterministic demo mode with seeded jobs, rules, reservations, and execution history
- Next.js dashboard that shows:
  - seeded job intents
  - current estimated cost per job
  - rule targets and fallback caps
  - reservation inventory
  - execution runs
  - demo reset
- Adapter boundaries for later replacement with real SemiAnalysis price, trading, and training APIs

## Demo data

By default the backend runs in `DATA_MODE=demo`, which seeds repeatable mock data automatically.

The seeded demo includes:

- 4 compute markets
- 6 job intents
- active, paused, and triggered rules
- pre-populated reservations
- pre-populated execution runs
- visible storyline examples:
  - buy and schedule successfully
  - fallback buy near deadline
  - schedule failure followed by unwind
  - untouched armed opportunity

If the UI ever drifts after playing with it, use the **Reset Demo** button or call `POST /scheduler/demo/reset`.

## Localhost setup

### 1. Backend

```bash
cd /Users/nav/Desktop/SemiAnal-Hack/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Backend URLs:

- API: `http://localhost:8000`
- Docs: `http://localhost:8000/docs`

### 2. Frontend

```bash
cd /Users/nav/Desktop/SemiAnal-Hack/frontend
npm install
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 npm run dev
```

Frontend URL:

- App: `http://localhost:3000`

## Scheduler API

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/scheduler/jobs` | `GET` | List seeded and user-created job intents |
| `/scheduler/jobs` | `POST` | Create a new job intent |
| `/scheduler/jobs/{id}` | `PATCH` | Update a job intent |
| `/scheduler/rules` | `GET` | List trading rules with current estimates |
| `/scheduler/rules` | `POST` | Create a rule for a job |
| `/scheduler/rules/{id}` | `PATCH` | Update a rule |
| `/scheduler/rules/{id}/reset` | `POST` | Re-arm a triggered or errored rule |
| `/scheduler/reservations` | `GET` | List reserved compute inventory |
| `/scheduler/runs` | `GET` | List execution history |
| `/scheduler/status` | `GET` | Scheduler status and market snapshots |
| `/scheduler/demo/reset` | `POST` | Reload the deterministic demo state |

The legacy summary endpoints still exist too:

- `/portfolio`
- `/signals`
- `/alpha`
- `/price-feed`
- `/health`

## GitHub workflow for this repo

This repo is connected directly to:

- `origin = https://github.com/Sashank-Singh/Semi_fluid_hacks`

The working branch for this feature is:

- `codex/compute-trading-scheduler-v1`

If you want your work visible on GitHub in that repo, the basic flow is:

### 1. Check your branch

```bash
cd /Users/nav/Desktop/SemiAnal-Hack
git branch --show-current
```

You should see:

```bash
codex/compute-trading-scheduler-v1
```

### 2. Commit your changes

```bash
git status
git add .
git commit -m "Add compute trading scheduler demo"
```

### 3. Push the branch to GitHub

```bash
git push -u origin codex/compute-trading-scheduler-v1
```

### 4. Open a pull request into `main`

After pushing, open the GitHub repo page for `Sashank-Singh/Semi_fluid_hacks`. GitHub will usually show a **Compare & pull request** button automatically for the branch you just pushed.

If not, open a PR manually with:

- base branch: `main`
- compare branch: `codex/compute-trading-scheduler-v1`

## Verification

Backend:

```bash
cd /Users/nav/Desktop/SemiAnal-Hack/backend
./.venv/bin/python -m unittest discover -s tests -v
```

Frontend:

```bash
cd /Users/nav/Desktop/SemiAnal-Hack/frontend
npm run lint
npm run build
```
