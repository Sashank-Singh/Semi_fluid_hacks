"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

interface PortfolioResponse {
  compute_assets: Record<string, number>;
  expected_return: number;
  risk_score: number;
}

interface OrderEntry {
  order_id: string;
  listing_name: string;
  action: "buy" | "sell" | "train";
  hours: number;
  notional: number;
  price_per_hour: number;
  timestamp: number;
}

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<PortfolioResponse | null>(null);
  const [history, setHistory] = useState<Record<string, OrderEntry[]>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchPortfolio = async () => {
      try {
        const [portfolioRes, historyRes] = await Promise.all([
          fetch(`${API_BASE}/portfolio`),
          fetch(`${API_BASE}/portfolio/history`)
        ]);
        if (!portfolioRes.ok || !historyRes.ok) throw new Error("Failed to fetch portfolio");
        const portfolioData = await portfolioRes.json();
        const historyData = await historyRes.json();
        setPortfolio(portfolioData);
        setHistory(historyData);
      } catch (err) {
        console.error(err);
        setError("Failed to load portfolio");
      }
    };
    fetchPortfolio();
  }, []);

  return (
    <>
        <header className="terminal-header">
          <div>
            <p className="section-title">Compute Portfolio</p>
            <h1 className="hero-title">Your GPU Positions</h1>
            <p className="muted" style={{ maxWidth: "38rem" }}>
              Track your compute holdings, trading history, and performance metrics across GPU assets.
            </p>
          </div>
          {portfolio && (
            <div style={{ textAlign: "right" }}>
              <p className="hero-price">{portfolio.expected_return > 0 ? '+' : ''}{(portfolio.expected_return * 100).toFixed(1)}%<span style={{ fontSize: "1rem" }}> expected return</span></p>
              <div className="hero-meta">
                <span className="pill">Risk Score: {portfolio.risk_score.toFixed(2)}</span>
                <span className="pill">{Object.keys(portfolio.compute_assets).length} positions</span>
              </div>
            </div>
          )}
        </header>

        {error && (
          <section className="panel" style={{ borderColor: "var(--danger)", color: "var(--danger)", padding: "1rem", borderRadius: "1rem" }}>
            {error}
          </section>
        )}

        <section className="panel">
          <h2>Compute Holdings</h2>
          <div className="grid" style={{ gap: "1rem", marginTop: "1rem" }}>
            {portfolio && Object.entries(portfolio.compute_assets).map(([asset, hours]) => (
              <div
                key={asset}
                className="panel soft"
                style={{ padding: "1rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}
              >
                <div>
                  <p style={{ color: "var(--muted)", textTransform: "uppercase", fontSize: "0.75rem", letterSpacing: "0.08em" }}>
                    {asset.replace('_hours', '')}
                  </p>
                  <p style={{ fontSize: "1.5rem", fontWeight: 600 }}>{hours.toFixed(0)} hours</p>
                </div>
                <Link href={`/marketplace/${asset.replace('_hours', '')}`} className="btn">
                  Trade
                </Link>
              </div>
            ))}
            {portfolio && Object.keys(portfolio.compute_assets).length === 0 && (
              <p className="muted">No compute positions yet. Buy some GPU time to get started.</p>
            )}
          </div>
        </section>

        <section className="panel">
          <h2>Recent Orders</h2>
          <div style={{ marginTop: "1rem" }}>
            {Object.entries(history).map(([asset, orders]) => (
              <div key={asset} style={{ marginBottom: "1.5rem" }}>
                <h3 style={{ fontSize: "1.1rem", marginBottom: "0.75rem" }}>{asset}</h3>
                <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "0.75rem" }}>
                  {orders.slice(-5).reverse().map((order) => (
                    <div key={order.order_id} className="panel soft" style={{ padding: "0.75rem", fontSize: "0.9rem" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.5rem" }}>
                        <span className="pill" style={{
                          borderColor: order.action === 'buy' ? 'var(--accent)' : order.action === 'sell' ? 'var(--danger)' : 'var(--muted)',
                          color: order.action === 'buy' ? 'var(--accent)' : order.action === 'sell' ? 'var(--danger)' : 'var(--muted)'
                        }}>
                          {order.action.toUpperCase()}
                        </span>
                        <span className="muted">{new Date(order.timestamp * 1000).toLocaleDateString()}</span>
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <span>{order.hours}h @ ${order.price_per_hour.toFixed(2)}/hr</span>
                        <span>${order.notional.toFixed(2)} total</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
            {Object.keys(history).length === 0 && (
              <p className="muted">No trading history yet.</p>
            )}
          </div>
        </section>
    </>
  );
}
