"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

interface PortfolioResponse {
  compute_assets: Record<string, number>;
  expected_return: number;
  risk_score: number;
}

interface SignalResponse {
  name: string;
  category: "demand" | "supply";
  value: number;
  direction: "up" | "down" | "flat";
  description: string;
  prediction: number;
  prediction_horizon_minutes: number;
  confidence: number;
  last_updated: number;
}

interface AlphaResponse {
  score: number;
  action: "buy" | "sell" | "hold";
  confidence: number;
}

interface PricePoint {
  timestamp: number;
  price: number;
}

const fetchJSON = async <T,>(path: string): Promise<T> => {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`Failed to fetch ${path}`);
  return res.json();
};

const actionPalette: Record<AlphaResponse["action"], string> = {
  buy: "var(--accent)",
  sell: "var(--danger)",
  hold: "var(--muted)",
};

function formatTimestamp(ts: number) {
  const date = new Date(ts * 1000);
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`;
}

export default function DashboardPage() {
  const [portfolio, setPortfolio] = useState<PortfolioResponse | null>(null);
  const [signals, setSignals] = useState<SignalResponse[]>([]);
  const [alpha, setAlpha] = useState<AlphaResponse | null>(null);
  const [priceFeed, setPriceFeed] = useState<PricePoint[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refreshData = async () => {
    try {
      const [portfolioRes, signalsRes, alphaRes, priceRes] = await Promise.all([
        fetchJSON<PortfolioResponse>("/portfolio"),
        fetchJSON<SignalResponse[]>("/signals"),
        fetchJSON<AlphaResponse>("/alpha"),
        fetchJSON<PricePoint[]>("/price-feed"),
      ]);
      setPortfolio(portfolioRes);
      setSignals(signalsRes);
      setAlpha(alphaRes);
      setPriceFeed(priceRes);
      setError(null);
    } catch (err) {
      console.error(err);
      setError("API unavailable. Start FastAPI backend?");
    }
  };

  useEffect(() => {
    refreshData();
    const interval = setInterval(refreshData, 15_000);
    return () => clearInterval(interval);
  }, []);

  const positionNarrative = useMemo(() => {
    if (!alpha || !portfolio) return "Awaiting signals";
    const sentiment = alpha.action === "buy" ? "accumulating" : alpha.action === "sell" ? "lightening" : "holding";
    const headline = `Desk is ${sentiment} compute futures with ${(alpha.confidence * 100).toFixed(0)}% conviction.`;
    const largest = Object.entries(portfolio.compute_assets).sort((a, b) => b[1] - a[1])[0];
    return `${headline} Largest line item: ${largest?.[0] ?? ""} at ${largest ? largest[1].toFixed(0) : 0} hours.`;
  }, [alpha, portfolio]);

  const latestPrice = useMemo(() => {
    if (!priceFeed.length) return null;
    return priceFeed[priceFeed.length - 1].price;
  }, [priceFeed]);

  const navLinks = [
    { label: "Dashboard", href: "#overview" },
    { label: "Market", href: "/marketplace" },
    { label: "Portfolio", href: "/portfolio" },
    { label: "Trade Tape", href: "/exchange" },
    { label: "Schedule", href: "/schedule" },
    { label: "Signals", href: "#signals" },
  ];

  return (
    <>
      <section className="panel" id="overview">
          <header style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <span className="section-title">Compute Alpha</span>
            <h1 style={{ fontSize: "clamp(1.8rem, 4vw, 3rem)", fontWeight: 600 }}>Trading desk for GPU capacity</h1>
            <p className="muted" style={{ maxWidth: "46rem" }}>
              We monitor AI signal velocity, forecast compute pressure, and position ahead of the market using a lightweight alpha engine.
            </p>
          </header>
          <div className="grid grid-3" style={{ marginTop: "2rem" }}>
            <div className="panel soft">
              <p className="muted">Expected Return</p>
              <p className="kpi-value">{portfolio ? `${(portfolio.expected_return * 100).toFixed(1)}%` : "--"}</p>
            </div>
            <div className="panel soft">
              <p className="muted">Risk Score</p>
              <p className="kpi-value">{portfolio ? portfolio.risk_score.toFixed(2) : "--"}</p>
            </div>
            <div className="panel soft">
              <p className="muted">Alpha Action</p>
              <p className="kpi-value" style={{ color: alpha ? actionPalette[alpha.action] : "var(--text)" }}>{alpha ? alpha.action.toUpperCase() : "--"}</p>
            </div>
          </div>
        </section>

        {error && (
          <section className="card" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>
            {error}
          </section>
        )}

        <section className="grid" id="market" style={{ gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)", gap: "1.5rem" }}>
          <article className="panel">
            <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.25rem", gap: "1rem" }}>
              <div>
                <h2 style={{ fontSize: "1.4rem" }}>GPU Price Pressure</h2>
                <p className="muted">Synthetic spot feed, refreshed every 15s</p>
              </div>
              <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <span className="pill" style={{ borderColor: "#2a2a2a", color: "#f5f5f5" }}>
                  Current {latestPrice ? `$${latestPrice.toFixed(2)}/hr` : "--"}
                </span>
                <span className="muted" style={{ fontSize: "0.85rem" }}>UTC</span>
              </div>
            </header>
            <div style={{ height: 260 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={priceFeed} margin={{ top: 10, left: 0, right: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#ffffff" stopOpacity={0.7} />
                      <stop offset="100%" stopColor="#ffffff" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="timestamp" tickFormatter={formatTimestamp} stroke="#ffffff" tick={{ fill: "#f5f5f5" }} />
                  <YAxis stroke="#ffffff" tick={{ fill: "#f5f5f5" }} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{ background: "#0f0f0f", border: "1px solid #2a2a2a", borderRadius: "0.75rem", color: "#f1f1f1" }}
                    labelFormatter={(value) => `Time: ${formatTimestamp(Number(value))}`}
                  />
                  <Area type="monotone" dataKey="price" stroke="#ffffff" fill="url(#priceGradient)" strokeWidth={3} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </article>
          <article className="panel">
            <h2 style={{ fontSize: "1.4rem", marginBottom: "0.5rem" }}>Alpha Engine</h2>
            <p className="muted" style={{ marginBottom: "1rem" }}>score = demand signals − supply signals</p>
            <div style={{ textAlign: "center" }}>
              <p style={{ fontSize: "3rem", fontWeight: 600 }}>{alpha ? alpha.score.toFixed(1) : "--"}</p>
              <p style={{ color: actionPalette[alpha?.action ?? "hold"], fontWeight: 600 }}>{alpha?.action.toUpperCase() ?? "--"}</p>
              <p className="muted">Confidence {(alpha?.confidence ?? 0) * 100}%</p>
            </div>
            <div style={{ marginTop: "1.5rem", fontSize: "0.95rem", color: "var(--muted)" }}>{positionNarrative}</div>
          </article>
        </section>

        <section className="grid grid-2" id="portfolio">
          <article className="panel">
            <h2 style={{ marginBottom: "0.75rem" }}>Compute Portfolio</h2>
            <div className="grid" style={{ gap: "0.75rem" }}>
              {portfolio &&
                Object.entries(portfolio.compute_assets).map(([asset, hours]) => (
                  <div
                    key={asset}
                    className="panel soft"
                    style={{ padding: "0.9rem 1rem" }}
                  >
                    <p style={{ color: "var(--muted)", textTransform: "uppercase", fontSize: "0.75rem", letterSpacing: "0.08em" }}>{asset}</p>
                    <p style={{ fontSize: "1.5rem", fontWeight: 600 }}>{hours.toFixed(0)} hrs</p>
                  </div>
                ))}
            </div>
          </article>
          <article className="panel" id="trade-tape">
            <h2 style={{ marginBottom: "0.75rem" }}>Trade Tape</h2>
            <ul style={{ listStyle: "none", display: "flex", flexDirection: "column", gap: "0.6rem" }}>
              {[
                "Edge fund adds H100 futures",
                "Model launch triggers long bias",
                "Liquidity sweep captured",
              ].map((item, idx) => (
                <li key={item} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.95rem" }}>
                  <span>{item}</span>
                  <span style={{ color: idx % 2 === 0 ? "var(--accent)" : "var(--accent-2)" }}>{idx % 2 === 0 ? "+180bps" : "+95bps"}</span>
                </li>
              ))}
            </ul>
          </article>
        </section>

        <section className="panel" id="signals">
          <h2>Signals Monitor</h2>
          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "1rem" }}>
            {signals.map((signal) => {
              const delta = signal.prediction - signal.value;
              const changePercent = Math.abs(delta / signal.value * 100);
              const changeDirection = delta >= 0 ? "accelerating" : "cooling";
              const directionText = signal.direction === "up" ? "UP" : signal.direction === "down" ? "DOWN" : signal.direction.toUpperCase();
              return (
                <div key={signal.name} className="panel soft" style={{ borderRadius: "1rem", display: "flex", flexDirection: "column", gap: "0.8rem", padding: "1.25rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                    <p className="muted" style={{ textTransform: "uppercase", letterSpacing: "0.08em", fontSize: "0.75rem" }}>{signal.category} signal</p>
                    <span className="pill" style={{
                      borderColor: signal.direction === "up" ? "var(--accent)" : signal.direction === "down" ? "var(--danger)" : "var(--muted)",
                      color: signal.direction === "up" ? "var(--accent)" : signal.direction === "down" ? "var(--danger)" : "var(--muted)"
                    }}>
                      {directionText}
                    </span>
                  </div>
                  <h3 style={{ fontSize: "1.1rem", fontWeight: 600 }}>{signal.name}</h3>
                  <p style={{ fontSize: "3rem", fontWeight: 600, margin: 0 }}>{signal.value.toFixed(0)}</p>
                  <p className="muted" style={{ fontSize: "0.85rem", marginTop: "0.5rem" }}>
                    {signal.name} {changeDirection} by {changePercent.toFixed(1)}%
                  </p>
                </div>
              );
            })}
          </div>
        </section>
    </>
  );
}
