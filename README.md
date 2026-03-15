# Compute Alpha

Trading intelligence for GPU compute. Compute Alpha treats GPU hours like a commodity desk: it watches AI demand shocks, power/infra telemetry, and procurement signals to predict short-term price pressure, recommends trades, and enforces risk controls.

## Core features
1. **Signal ingestion + attribution** – Demand vs. supply signals tagged by origin (news, power, procurement, market) with weights and narrative copy.
2. **Alpha Engine** – Simple scoring model (weighted demand − supply) with confidence, pulse animation when actions flip.
3. **Scenario Simulator** – Event cards (foundation model launch, datacenter outage, new cluster) replay annotated price trajectories for a cinematic demo.
4. **Backtest strip** – Synthetic 24h strategy vs. benchmark PnL plus hit rate sparkline.
5. **Order execution hook** – Mock POST endpoint stages BUY/SELL with adjustable hour size; logs orders for future automation with Fluidstack.
6. **Risk controls panel** – Exposes max drawdown, stop-loss, exposure caps, power guardrails to show real-desk thinking.
7. **Infrastructure lens** – Regional power/cooling metrics tying compute to grid realities (“South Bay power draw +12%”).
8. **Portfolio clarity** – Each asset shows hours, implied $/hr, and notional exposure.
9. **Error handling & responsive UI** – Inline alert instructs how to start the backend; layout is mobile-friendly minimalist black.

## Architecture

```
FastAPI (backend/main.py)
 ├── /portfolio, /signals, /alpha, /price-feed
 ├── /scenarios, /backtest, /orders, /risk-controls, /infrastructure
 └── Procedural generators simulate demand shocks, track mock order log

Next.js 14 (frontend/app)
 └── Client dashboard fetches JSON APIs, renders charts (Recharts) & controls

Data Flow: Signals → Alpha score → Scenario/backtest modules → Order hook & risk
```

## Getting started

### 1. Backend (FastAPI)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate  # optional
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API lives at `http://localhost:8000`. Visit `/docs` for Swagger.

### 2. Frontend (Next.js)
```bash
cd frontend
npm install
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev
```

App runs on `http://localhost:3000`. Adjust `NEXT_PUBLIC_API_BASE` if backend URL differs.

## Demo flow (suggested pitch)
1. **Setup the problem** – “GPU hours are the new commodity; there’s no Bloomberg for compute.”
2. **Walk the dashboard top row** – Expected return, risk, alpha action (note the pulse).
3. **Run a scenario** – Click “Foundation Model Launch”. Chart switches to bright white incline; highlight annotation + action change.
4. **Show backtest** – “Strategy beat passive +2.4% last day, 63% hit rate.”
5. **Stage a trade** – Drag slider to 150 hrs, click Stage BUY; mention future hook into Fluidstack clusters.
6. **Point to infrastructure lens** – “South Bay load +12% → we know power risk before it hits tokens.”
7. **Close with roadmap/ask** – Real feeds (news APIs, telemetry) + DGX hardware would make this production-ready.

## API reference (summary)

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/portfolio` | GET | Simulated asset mix, expected return, risk score |
| `/signals` | GET | Weighted demand/supply signals with origin + description |
| `/alpha` | GET | Alpha score, action, confidence |
| `/price-feed` | GET | Live-ish price points (default 30) |
| `/training-cost-index` | GET | Blended GPU + electricity cost history + current | 
| `/scenarios` | GET | Prebuilt event trajectories (future) |
| `/backtest` | GET | 24h strategy vs. benchmark PnL series + summary (future) |
| `/orders` | POST | `{ action, size_hours }` → mocked receipt, logs order (future) |
| `/risk-controls` | GET | Max drawdown, stop loss, exposure cap, guardrails (future) |
| `/infrastructure` | GET | Region-level power + cooling stats (future) |
| `/health` | GET | Basic status + order count |

## Roadmap ideas
- Swap procedural signals with real feeds (news API, Fluidstack telemetry, SLURM queue stats).
- WebSocket/SSE push for lower-latency updates + UI animations.
- Expand backtest horizons + scenario authoring UI.
- Integrate real execution target (Fluidstack managed cluster or GPU marketplace).
- Add LLM-powered classifier to auto-tag news into demand/supply categories.

## Credits / acknowledgements
- Built for the **SemiAnalysis × Fluidstack “Power to Prefill”** hackathon.
- Uses FastAPI + Next.js + Recharts + Lexend font.

Got questions or want to extend it? Ping in the event Discord or open an issue.