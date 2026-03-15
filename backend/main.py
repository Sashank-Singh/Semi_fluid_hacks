from __future__ import annotations

import logging
import os
import random
import time
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

import requests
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
    predicted_value: float
    prediction_horizon_minutes: int
    confidence: float
    last_updated: float


class AlphaScore(BaseModel):
    score: float
    action: Literal["buy", "sell", "hold"]
    confidence: float


class PricePoint(BaseModel):
    timestamp: float
    price: float


class TrainingCostIndexPoint(BaseModel):
    timestamp: float
    gpu_price: float
    electricity_price: float
    value: float


class TrainingCostIndexResponse(BaseModel):
    current_value: float
    gpu_price: float
    electricity_price: float
    history: list[TrainingCostIndexPoint]


class GpuListing(BaseModel):
    segment: str
    name: str
    slug: str
    architecture: str
    vram: str
    availability: Literal["High", "Med", "Low"]
    gpu_count: int
    price_per_hour: float
    price_range_low: float
    price_range_high: float
    price_history: list[PricePoint] | None = None


class OrderRequest(BaseModel):
    listing_name: str
    action: Literal["buy", "sell", "train"]
    hours: float
    limit_price: float | None = None


class OrderResponse(BaseModel):
    order_id: str
    listing_name: str
    action: Literal["buy", "sell", "train"]
    hours: float
    notional: float
    price_per_hour: float
    limit_price: float | None
    timestamp: float


class JobRequest(BaseModel):
    listing_name: str
    start_time: str
    hours: float
    notes: str | None = None
    repo_url: str | None = None
    entry_command: str | None = None
    dataset: str | None = None


class JobResponse(BaseModel):
    job_id: str
    listing_name: str
    start_time: str
    hours: float
    notes: str | None
    status: Literal["scheduled", "queued"]
    repo_url: str | None
    entry_command: str | None
    dataset: str | None


class P2POfferRequest(BaseModel):
    owner: str
    listing_slug: str
    hours: float
    price_per_hour: float


class P2POffer(BaseModel):
    offer_id: str
    owner: str
    listing_slug: str
    listing_name: str
    hours: float
    price_per_hour: float
    status: Literal["open", "filled", "cancelled"]
    created_at: float


class P2PFillRequest(BaseModel):
    buyer: str | None = None


random.seed(42)

TCI_GPU_COEFF = float(os.getenv("TCI_GPU_COEFF", "1.0"))
TCI_ELECTRICITY_COEFF = float(os.getenv("TCI_ELECTRICITY_COEFF", "1.0"))
ELECTRICITY_BASE_PRICE = float(os.getenv("ELECTRICITY_BASE_PRICE", "0.42"))
GRIDSTATUS_API_KEY = os.getenv("GRIDSTATUS_API_KEY")
GRIDSTATUS_ISO = os.getenv("GRIDSTATUS_ISO", "CAISO")
GRIDSTATUS_MARKET = os.getenv("GRIDSTATUS_MARKET", "RT5")
GRIDSTATUS_LOCATION = os.getenv("GRIDSTATUS_LOCATION", "CAISO:PGAE-APND")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("compute-alpha")


def _slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("/", "-")


def _rolling_wave(base: float, amplitude: float, period_minutes: float, noise: float) -> float:
    """Procedurally generate a smooth-ish signal."""
    now = time.time() / 60.0
    wave = amplitude * (1 + random.uniform(-noise, noise)) * (
        0.5 + 0.5 * random.random()
    )
    return max(base + wave * (1 if random.random() > 0.5 else -1), 0.0)


@app.get("/portfolio", response_model=Portfolio)
def get_portfolio() -> Portfolio:
    compute_assets: dict[str, float] = {}
    for slug, adjustments in ORDER_ADJUSTMENTS.items():
        compute_assets[f"{slug}_hours"] = round(max(adjustments, 0.0), 2)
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
    trend_bias = delta * random.uniform(0.3, 0.7)
    predicted_value = round(max(value + trend_bias, 0), 2)
    confidence = round(min(max(abs(delta) / 20, 0.15), 0.9), 2)
    description = "{} {} by {:.1f}%".format(
        name,
        "accelerating" if direction == "up" else "cooling" if direction == "down" else "steady",
        abs(delta) / max(previous, 1) * 100,
    )
    return Signal(
        name=name,
        category=category,
        value=value,
        direction=direction,
        description=description,
        predicted_value=predicted_value,
        prediction_horizon_minutes=60,
        confidence=confidence,
        last_updated=time.time(),
    )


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


RAW_GPU_MARKETPLACE = [
    {"segment": "Flagship", "name": "B200", "architecture": "Blackwell", "vram": "192GB", "availability": "Low", "gpu_count": 6, "price_per_hour": 3.13, "price_range_low": 2.81, "price_range_high": 11.40},
    {"segment": "Flagship", "name": "H200 NVL", "architecture": "Hopper", "vram": "141GB", "availability": "Low", "gpu_count": 6, "price_per_hour": 2.22, "price_range_low": 1.87, "price_range_high": 3.20},
    {"segment": "Flagship", "name": "H200", "architecture": "Hopper", "vram": "141GB", "availability": "Med", "gpu_count": 6, "price_per_hour": 2.06, "price_range_low": 1.94, "price_range_high": 3.35},
    {"segment": "Flagship", "name": "H100 SXM", "architecture": "Hopper", "vram": "80GB", "availability": "Low", "gpu_count": 6, "price_per_hour": 1.53, "price_range_low": 0.80, "price_range_high": 6.67},
    {"segment": "Flagship", "name": "H100 NVL", "architecture": "Hopper", "vram": "94GB", "availability": "Low", "gpu_count": 6, "price_per_hour": 1.51, "price_range_low": 1.33, "price_range_high": 2.27},
    {"segment": "Flagship", "name": "RTX PRO 6000 S", "architecture": "Blackwell", "vram": "48GB", "availability": "Med", "gpu_count": 6, "price_per_hour": 0.99, "price_range_low": 0.27, "price_range_high": 1.61},
    {"segment": "Flagship Consumer", "name": "RTX PRO 6000 WS", "architecture": "Blackwell", "vram": "96GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.80, "price_range_low": 0.39, "price_range_high": 1.47},
    {"segment": "Flagship Consumer", "name": "RTX 5090", "architecture": "Blackwell", "vram": "32GB", "availability": "High", "gpu_count": 3, "price_per_hour": 0.37, "price_range_low": 0.13, "price_range_high": 1.33},
    {"segment": "Flagship Consumer", "name": "RTX 4090", "architecture": "Ada Lovelace", "vram": "24GB", "availability": "High", "gpu_count": 3, "price_per_hour": 0.28, "price_range_low": 0.11, "price_range_high": 1.33},
    {"segment": "Blackwell", "name": "RTX PRO 4000", "architecture": "Blackwell", "vram": "16GB", "availability": "Low", "gpu_count": 5, "price_per_hour": 0.19, "price_range_low": 0.15, "price_range_high": 0.25},
    {"segment": "Blackwell", "name": "RTX 5080", "architecture": "Blackwell", "vram": "16GB", "availability": "Med", "gpu_count": 5, "price_per_hour": 0.13, "price_range_low": 0.09, "price_range_high": 0.52},
    {"segment": "Blackwell", "name": "RTX 5070 Ti", "architecture": "Blackwell", "vram": "16GB", "availability": "Med", "gpu_count": 5, "price_per_hour": 0.09, "price_range_low": 0.05, "price_range_high": 1.27},
    {"segment": "Blackwell", "name": "RTX 5070", "architecture": "Blackwell", "vram": "12GB", "availability": "Low", "gpu_count": 5, "price_per_hour": 0.08, "price_range_low": 0.05, "price_range_high": 0.53},
    {"segment": "Blackwell", "name": "RTX 5060 Ti", "architecture": "Blackwell", "vram": "16GB", "availability": "High", "gpu_count": 5, "price_per_hour": 0.07, "price_range_low": 0.04, "price_range_high": 0.84},
    {"segment": "Ada Lovelace", "name": "L40S", "architecture": "Ada Lovelace", "vram": "48GB", "availability": "Med", "gpu_count": 8, "price_per_hour": 0.47, "price_range_low": 0.45, "price_range_high": 1.20},
    {"segment": "Ada Lovelace", "name": "RTX 4080", "architecture": "Ada Lovelace", "vram": "16GB", "availability": "Low", "gpu_count": 8, "price_per_hour": 0.15, "price_range_low": 0.11, "price_range_high": 0.24},
    {"segment": "Ada Lovelace", "name": "RTX 4080S", "architecture": "Ada Lovelace", "vram": "16GB", "availability": "Low", "gpu_count": 8, "price_per_hour": 0.12, "price_range_low": 0.01, "price_range_high": 0.80},
    {"segment": "Ada Lovelace", "name": "RTX 4070S Ti", "architecture": "Ada Lovelace", "vram": "16GB", "availability": "Med", "gpu_count": 8, "price_per_hour": 0.12, "price_range_low": 0.05, "price_range_high": 0.47},
    {"segment": "Ada Lovelace", "name": "RTX 4060 Ti", "architecture": "Ada Lovelace", "vram": "8GB", "availability": "Med", "gpu_count": 8, "price_per_hour": 0.08, "price_range_low": 0.03, "price_range_high": 0.96},
    {"segment": "Ada Lovelace", "name": "RTX 4070S", "architecture": "Ada Lovelace", "vram": "12GB", "availability": "Low", "gpu_count": 8, "price_per_hour": 0.08, "price_range_low": 0.06, "price_range_high": 0.24},
    {"segment": "Ada Lovelace", "name": "RTX 4070 Ti", "architecture": "Ada Lovelace", "vram": "12GB", "availability": "Med", "gpu_count": 8, "price_per_hour": 0.08, "price_range_low": 0.05, "price_range_high": 0.40},
    {"segment": "Ada Lovelace", "name": "RTX 4070", "architecture": "Ada Lovelace", "vram": "12GB", "availability": "Med", "gpu_count": 8, "price_per_hour": 0.07, "price_range_low": 0.04, "price_range_high": 0.27},
    {"segment": "Ampere", "name": "A100 SXM4", "architecture": "Ampere", "vram": "80GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.73, "price_range_low": 0.25, "price_range_high": 1.33},
    {"segment": "Ampere", "name": "A100 PCIe", "architecture": "Ampere", "vram": "80GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.67, "price_range_low": 0.29, "price_range_high": 40.00},
    {"segment": "Ampere", "name": "RTX A6000", "architecture": "Ampere", "vram": "48GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.37, "price_range_low": 0.12, "price_range_high": 2.16},
    {"segment": "Ampere", "name": "A40", "architecture": "Ampere", "vram": "48GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.29, "price_range_low": 0.29, "price_range_high": 0.60},
    {"segment": "Ampere", "name": "RTX A5000", "architecture": "Ampere", "vram": "24GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.15, "price_range_low": 0.01, "price_range_high": 0.33},
    {"segment": "Ampere", "name": "RTX 3090", "architecture": "Ampere", "vram": "24GB", "availability": "High", "gpu_count": 14, "price_per_hour": 0.13, "price_range_low": 0.05, "price_range_high": 1.49},
    {"segment": "Ampere", "name": "RTX 3090 Ti", "architecture": "Ampere", "vram": "24GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.13, "price_range_low": 0.07, "price_range_high": 0.24},
    {"segment": "Ampere", "name": "RTX 3080 Ti", "architecture": "Ampere", "vram": "12GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.09, "price_range_low": 0.04, "price_range_high": 0.80},
    {"segment": "Ampere", "name": "RTX A4000", "architecture": "Ampere", "vram": "16GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.08, "price_range_low": 0.05, "price_range_high": 0.93},
    {"segment": "Ampere", "name": "RTX 3080", "architecture": "Ampere", "vram": "10GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.07, "price_range_low": 0.04, "price_range_high": 40.00},
    {"segment": "Ampere", "name": "RTX 3060", "architecture": "Ampere", "vram": "12GB", "availability": "High", "gpu_count": 14, "price_per_hour": 0.05, "price_range_low": 0.02, "price_range_high": 0.80},
    {"segment": "Ampere", "name": "RTX 3070", "architecture": "Ampere", "vram": "8GB", "availability": "Med", "gpu_count": 14, "price_per_hour": 0.05, "price_range_low": 0.01, "price_range_high": 0.73},
    {"segment": "Ampere", "name": "RTX 3060 Ti", "architecture": "Ampere", "vram": "8GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.05, "price_range_low": 0.01, "price_range_high": 1.60},
    {"segment": "Ampere", "name": "RTX A2000", "architecture": "Ampere", "vram": "6GB", "availability": "Low", "gpu_count": 14, "price_per_hour": 0.03, "price_range_low": 0.03, "price_range_high": 0.15},
    {"segment": "Turing", "name": "Q RTX 8000", "architecture": "Turing", "vram": "48GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.24, "price_range_low": 0.21, "price_range_high": 1.33},
    {"segment": "Turing", "name": "RTX 2080 Ti", "architecture": "Turing", "vram": "11GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.06, "price_range_low": 0.03, "price_range_high": 0.27},
    {"segment": "Turing", "name": "RTX 2060 Super", "architecture": "Turing", "vram": "8GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.04, "price_range_low": 0.03, "price_range_high": 0.80},
    {"segment": "Volta", "name": "Tesla V100", "architecture": "Volta", "vram": "32GB", "availability": "Med", "gpu_count": 1, "price_per_hour": 0.02, "price_range_low": 0.01, "price_range_high": 0.33},
    {"segment": "Pascal", "name": "Quadro P4000", "architecture": "Pascal", "vram": "8GB", "availability": "Low", "gpu_count": 4, "price_per_hour": 0.05, "price_range_low": 0.04, "price_range_high": 0.67},
    {"segment": "Pascal", "name": "GTX 1080 Ti", "architecture": "Pascal", "vram": "11GB", "availability": "Low", "gpu_count": 4, "price_per_hour": 0.04, "price_range_low": 0.02, "price_range_high": 0.08},
    {"segment": "Pascal", "name": "Titan XP", "architecture": "Pascal", "vram": "12GB", "availability": "Low", "gpu_count": 4, "price_per_hour": 0.04, "price_range_low": 0.04, "price_range_high": 0.08},
    {"segment": "Pascal", "name": "GTX 1070 Ti", "architecture": "Pascal", "vram": "8GB", "availability": "Low", "gpu_count": 4, "price_per_hour": 0.03, "price_range_low": 0.03, "price_range_high": 0.08},
    {"segment": "Other", "name": "RTX 6000 Ada", "architecture": "Ada", "vram": "48GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.47, "price_range_low": 0.23, "price_range_high": 0.80},
    {"segment": "Other", "name": "RTX 5880 Ada", "architecture": "Ada", "vram": "48GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.33, "price_range_low": 0.33, "price_range_high": 0.47},
    {"segment": "Other", "name": "GTX 1660 Super", "architecture": "Turing", "vram": "6GB", "availability": "Low", "gpu_count": 3, "price_per_hour": 0.04, "price_range_low": 0.01, "price_range_high": 0.44},
]


GPU_MARKETPLACE: list[GpuListing] = [
    GpuListing(**entry, slug=_slugify(entry["name"])) for entry in RAW_GPU_MARKETPLACE
]

@app.get("/gpu-marketplace", response_model=list[GpuListing])
def get_gpu_marketplace() -> list[GpuListing]:
    return GPU_MARKETPLACE


@app.get("/gpu-marketplace/{slug}", response_model=GpuListing)
def get_gpu_listing(slug: str) -> GpuListing:
    listing = next((item for item in GPU_MARKETPLACE if item.slug == slug), None)
    if not listing:
        raise ValueError("Listing not found")
    history = get_price_feed()
    return listing.copy(update={"price_history": history})


ORDER_LOG: list[OrderResponse] = []
ORDER_ADJUSTMENTS: dict[str, float] = {}
ORDER_HISTORY: dict[str, list[OrderResponse]] = {}
CASH_BALANCE = 100_000.0
JOB_LOG: list[JobResponse] = []
P2P_OFFERS: list[P2POffer] = []


def _find_listing(name: str) -> GpuListing | None:
    for listing in GPU_MARKETPLACE:
        if listing.name == name:
            return listing
    return None


@app.post("/orders", response_model=OrderResponse)
def post_order(payload: OrderRequest) -> OrderResponse:
    listing = _find_listing(payload.listing_name)
    if not listing:
        raise ValueError("Listing not found")
    hours = max(payload.hours, 0.1)
    price_per_hour = payload.limit_price if payload.limit_price else listing.price_per_hour
    notional = round(hours * price_per_hour, 4)
    global CASH_BALANCE
    if payload.action == "buy" and notional > CASH_BALANCE:
        raise ValueError("Insufficient cash balance")
    if payload.action == "sell":
        current_holdings = ORDER_ADJUSTMENTS.get(listing.slug, 0.0)
        if hours > current_holdings:
            raise ValueError("Cannot sell more hours than currently held")
    order = OrderResponse(
        order_id=f"ORD-{len(ORDER_LOG) + 1:04d}",
        listing_name=listing.name,
        action=payload.action,
        hours=hours,
        notional=notional,
        price_per_hour=price_per_hour,
        limit_price=payload.limit_price,
        timestamp=time.time(),
    )
    ORDER_LOG.append(order)
    delta = hours if payload.action == "buy" else -hours
    ORDER_ADJUSTMENTS[listing.slug] = ORDER_ADJUSTMENTS.get(listing.slug, 0.0) + delta
    if payload.action == "buy":
        CASH_BALANCE -= notional
    else:
        CASH_BALANCE += notional
    history = ORDER_HISTORY.setdefault(listing.slug, [])
    history.append(order)
    return order


@app.get("/cash")
def get_cash() -> dict[str, float]:
    return {"balance": round(CASH_BALANCE, 2)}


@app.post("/cash/reload")
def reload_cash(amount: float = 100_000.0) -> dict[str, float]:
    global CASH_BALANCE
    CASH_BALANCE += max(amount, 0.0)
    return {"balance": round(CASH_BALANCE, 2)}


@app.get("/portfolio/history")
def get_portfolio_history() -> dict[str, list[OrderResponse]]:
    return ORDER_HISTORY


def _seed_p2p_market() -> None:
    if P2P_OFFERS:
        return
    for listing in random.sample(GPU_MARKETPLACE, k=min(5, len(GPU_MARKETPLACE))):
        hours = round(random.uniform(20, 120), 1)
        premium = random.uniform(-0.1, 0.2)
        offer = P2POffer(
            offer_id=f"OFFER-{uuid4().hex[:8]}",
            owner=random.choice(["HeliosFund", "EdgeLabs", "RetailNode"]),
            listing_slug=listing.slug,
            listing_name=listing.name,
            hours=hours,
            price_per_hour=round(listing.price_per_hour * (1 + premium), 3),
            status="open",
            created_at=time.time(),
        )
        P2P_OFFERS.append(offer)


@app.on_event("startup")
def _on_startup() -> None:
    _seed_p2p_market()


@app.get("/exchange/offers", response_model=list[P2POffer])
def get_exchange_offers(listing_slug: str | None = None) -> list[P2POffer]:
    offers = [offer for offer in P2P_OFFERS if offer.status == "open"]
    if listing_slug:
        offers = [offer for offer in offers if offer.listing_slug == listing_slug]
    return offers


@app.post("/exchange/offers", response_model=P2POffer)
def create_exchange_offer(payload: P2POfferRequest) -> P2POffer:
    listing = next((item for item in GPU_MARKETPLACE if item.slug == payload.listing_slug), None)
    if not listing:
        raise ValueError("Listing not found")
    offer = P2POffer(
        offer_id=f"OFFER-{uuid4().hex[:8]}",
        owner=payload.owner,
        listing_slug=listing.slug,
        listing_name=listing.name,
        hours=max(payload.hours, 0.1),
        price_per_hour=max(payload.price_per_hour, 0.01),
        status="open",
        created_at=time.time(),
    )
    P2P_OFFERS.append(offer)
    return offer


@app.post("/exchange/offers/{offer_id}/fill", response_model=P2POffer)
def fill_exchange_offer(offer_id: str, payload: P2PFillRequest | None = None) -> P2POffer:
    offer = next((item for item in P2P_OFFERS if item.offer_id == offer_id), None)
    if not offer or offer.status != "open":
        raise ValueError("Offer unavailable")
    offer.status = "filled"
    ORDER_ADJUSTMENTS[offer.listing_slug] = ORDER_ADJUSTMENTS.get(offer.listing_slug, 0.0) + offer.hours
    return offer


@app.get("/trades")
def get_recent_trades(limit: int = 10) -> list[dict[str, str | float]]:
    trades: list[dict[str, str | float]] = []
    for order in reversed(ORDER_LOG[-limit:]):
        trades.append(
            {
                "id": order.order_id,
                "listing_name": order.listing_name,
                "action": order.action,
                "hours": order.hours,
                "price_per_hour": order.price_per_hour,
                "timestamp": order.timestamp,
                "source": "desk",
            }
        )
    for offer in reversed(P2P_OFFERS[-limit:]):
        if offer.status == "filled":
            trades.append(
                {
                    "id": offer.offer_id,
                    "listing_name": offer.listing_name,
                    "action": "buy",
                    "hours": offer.hours,
                    "price_per_hour": offer.price_per_hour,
                    "timestamp": offer.created_at,
                    "source": "p2p",
                }
            )
    trades.sort(key=lambda t: t["timestamp"], reverse=True)
    return trades[:limit]


def _gridstatus_electricity_price() -> float | None:
    if not GRIDSTATUS_API_KEY:
        return None
    url = "https://api.gridstatus.io/v1/prices/lmp/latest"
    params = {
        "iso": GRIDSTATUS_ISO,
        "market": GRIDSTATUS_MARKET,
        "location": GRIDSTATUS_LOCATION,
    }
    headers = {"x-api-key": GRIDSTATUS_API_KEY}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=5)
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data")
        if not isinstance(data, list) or not data:
            return None
        entry = data[0]
        for key in ("lmp", "price", "value"):
            if key in entry and isinstance(entry[key], (int, float)):
                # GridStatus LMP is USD per MWh → convert to USD per kWh
                return max(float(entry[key]) / 1000.0, 0.0001)
    except Exception as exc:  # noqa: BLE001
        logger.warning("GridStatus pricing fetch failed: %s", exc)
    return None


def _electricity_price() -> float:
    live_price = _gridstatus_electricity_price()
    if live_price is not None:
        return round(live_price, 4)
    base = ELECTRICITY_BASE_PRICE
    fluctuation = random.uniform(-0.02, 0.035)
    return round(max(base + fluctuation, 0.05), 4)


@app.post("/jobs", response_model=JobResponse)
def post_job(payload: JobRequest) -> JobResponse:
    listing = _find_listing(payload.listing_name)
    if not listing:
        raise ValueError("Listing not found")
    job = JobResponse(
        job_id=f"JOB-{len(JOB_LOG) + 1:04d}",
        listing_name=listing.name,
        start_time=payload.start_time,
        hours=max(payload.hours, 0.1),
        notes=payload.notes,
        status="scheduled",
    )
    JOB_LOG.append(job)
    return job


def _electricity_price() -> float:
    base = ELECTRICITY_BASE_PRICE
    fluctuation = random.uniform(-0.02, 0.035)
    return round(max(base + fluctuation, 0.05), 4)


@app.get("/training-cost-index", response_model=TrainingCostIndexResponse)
def get_training_cost_index(points: int = 30) -> TrainingCostIndexResponse:
    price_history = get_price_feed(points)
    history: list[TrainingCostIndexPoint] = []
    for point in price_history:
        electricity_price = _electricity_price()
        combined_value = round(
            point.price * TCI_GPU_COEFF + electricity_price * TCI_ELECTRICITY_COEFF,
            4,
        )
        history.append(
            TrainingCostIndexPoint(
                timestamp=point.timestamp,
                gpu_price=point.price,
                electricity_price=electricity_price,
                value=combined_value,
            )
        )

    latest = history[-1] if history else None
    return TrainingCostIndexResponse(
        current_value=latest.value if latest else 0.0,
        gpu_price=latest.gpu_price if latest else 0.0,
        electricity_price=latest.electricity_price if latest else 0.0,
        history=history,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
