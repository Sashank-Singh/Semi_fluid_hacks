from __future__ import annotations

import random
import time
from datetime import datetime, timedelta
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Compute Alpha API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"] ,
    allow_headers=["*"],
)


class Portfolio(BaseModel):
    compute_assets: dict[str, float]
    expected_return: float
    risk_score: float


class Signal(BaseModel):
    name: str
    category: Literal["demand", "supply"]
    value: float
    direction: Literal["up", "down", "flat"]
    description: str


class AlphaScore(BaseModel):
    score: float
    action: Literal["buy", "sell", "hold"]
    confidence: float


class PricePoint(BaseModel):
    timestamp: float
    price: float


random.seed(42)


def _rolling_wave(base: float, amplitude: float, period_minutes: float, noise: float) -> float:
    """Procedurally generate a smooth-ish signal."""
    now = time.time() / 60.0
    wave = amplitude * (1 + random.uniform(-noise, noise)) * (
        0.5 + 0.5 * random.random()
    )
    return max(base + wave * (1 if random.random() > 0.5 else -1), 0.0)


@app.get("/portfolio", response_model=Portfolio)
def get_portfolio() -> Portfolio:
    compute_assets = {
        "A100_hours": round(120 + random.uniform(-10, 30), 2),
        "H100_hours": round(40 + random.uniform(-5, 10), 2),
        "TPUv5e_hours": round(75 + random.uniform(-15, 15), 2),
    }
    expected_return = round(0.15 + random.uniform(-0.05, 0.1), 3)
    risk_score = round(0.3 + random.uniform(-0.05, 0.08), 3)
    return Portfolio(
        compute_assets=compute_assets,
        expected_return=expected_return,
        risk_score=risk_score,
    )


def _signal(name: str, category: Literal["demand", "supply"], base: float) -> Signal:
    value = round(_rolling_wave(base, 15, 60, 0.2), 2)
    previous = base + random.uniform(-10, 10)
    delta = value - previous
    if abs(delta) < 2:
        direction: Literal["up", "down", "flat"] = "flat"
    else:
        direction = "up" if delta > 0 else "down"
    description = "{} {} by {:.1f}%".format(
        name,
        "accelerating" if direction == "up" else "cooling" if direction == "down" else "steady",
        abs(delta) / max(previous, 1) * 100,
    )
    return Signal(name=name, category=category, value=value, direction=direction, description=description)


@app.get("/signals", response_model=list[Signal])
def get_signals() -> list[Signal]:
    return [
        _signal("Model launches", "demand", 68),
        _signal("Training backlog", "demand", 72),
        _signal("Cloud GPU availability", "supply", 55),
        _signal("Secondary market listings", "supply", 48),
    ]


@app.get("/alpha", response_model=AlphaScore)
def get_alpha() -> AlphaScore:
    signals = get_signals()
    demand = sum(s.value for s in signals if s.category == "demand")
    supply = sum(s.value for s in signals if s.category == "supply")
    score = round((demand - supply) / max(len(signals), 1), 2)
    if score > 5:
        action: Literal["buy", "sell", "hold"] = "buy"
    elif score < -5:
        action = "sell"
    else:
        action = "hold"
    confidence = min(max(abs(score) / 10, 0.1), 0.95)
    return AlphaScore(score=score, action=action, confidence=confidence)


@app.get("/price-feed", response_model=list[PricePoint])
def get_price_feed(points: int = 30) -> list[PricePoint]:
    now = datetime.utcnow()
    base_price = 3.2
    feed: list[PricePoint] = []
    for i in range(points):
        timestamp = now - timedelta(minutes=points - i)
        price_variation = random.uniform(-0.3, 0.4)
        seasonal = 0.4 * random.random()
        price = max(base_price + price_variation + seasonal, 1)
        feed.append(PricePoint(timestamp=timestamp.timestamp(), price=round(price, 3)))
    return feed


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
