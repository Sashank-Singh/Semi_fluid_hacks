"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { PriceHistoryChart } from "./PriceHistoryChart";
import { TradeControls } from "./TradeControls";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type Listing = {
  segment: string;
  name: string;
  slug: string;
  architecture: string;
  vram: string;
  availability: "High" | "Med" | "Low";
  gpu_count: number;
  price_per_hour: number;
  price_range_low: number;
  price_range_high: number;
  price_history?: { timestamp: number; price: number }[];
  cuda_cores?: number;
};

type PortfolioResponse = {
  compute_assets: Record<string, number>;
};

type CashResponse = {
  balance: number;
};

type OrderEntry = {
  order_id: string;
  action: "buy" | "sell" | "train";
  hours: number;
  price_per_hour: number;
  timestamp: number;
};

type HistoryResponse = Record<string, OrderEntry[]>;

type TimeRange = "1H" | "1D" | "1W" | "ALL";

export default function MarketplaceListingPage({ params }: { params: { slug: string } }) {
  const [listing, setListing] = useState<Listing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cash, setCash] = useState<number | null>(null);
  const [ownedHours, setOwnedHours] = useState<number>(0);
  const [history, setHistory] = useState<OrderEntry[]>([]);
  const [displayPrice, setDisplayPrice] = useState<number | null>(null);
  const [priceSeries, setPriceSeries] = useState<{ timestamp: number; price: number }[]>([]);
  const baseSeriesRef = useRef<{ timestamp: number; price: number }[]>([]);
  const [priceChange, setPriceChange] = useState<number>(0);
  const [timeRange, setTimeRange] = useState<TimeRange>("24H");
  const [gflops, setGflops] = useState<number>(12.4);
  const [nodeHealth, setNodeHealth] = useState<number>(99.98);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(`${API_BASE}/gpu-marketplace/${params.slug}`);
        if (!res.ok) throw new Error("Listing not found");
        const data = await res.json();
        setListing(data);
        const seedSeries = data.price_history ?? [];
        baseSeriesRef.current = seedSeries;
        setPriceSeries(seedSeries);
      } catch (err) {
        console.error(err);
        setError("Unable to load listing. Ensure backend is running.");
      }
    };
    load();
  }, [params.slug]);

  useEffect(() => {
    const loadContext = async () => {
      if (!listing) return;
      try {
        const [portfolioRes, cashRes, historyRes] = await Promise.all([
          fetch(`${API_BASE}/portfolio`).then((res) => res.json() as Promise<PortfolioResponse>),
          fetch(`${API_BASE}/cash`).then((res) => res.json() as Promise<CashResponse>),
          fetch(`${API_BASE}/portfolio/history`).then((res) => res.json() as Promise<HistoryResponse>),
        ]);
        setCash(cashRes.balance);
        const assetKey = `${listing.slug}_hours`;
        setOwnedHours(portfolioRes.compute_assets[assetKey] ?? 0);
        setHistory(historyRes[listing.slug] ?? []);
      } catch (contextErr) {
        console.error(contextErr);
      }
    };
    loadContext();
  }, [listing?.slug]);

  useEffect(() => {
    if (!listing) return;
    const initialPrice = listing.price_per_hour;
    setDisplayPrice(initialPrice);
    const interval = setInterval(() => {
      setDisplayPrice((prev) => {
        const current = prev ?? initialPrice;
        const delta = (Math.random() - 0.48) * 0.002;
        const next = Math.max(0.01, Number((current + delta).toFixed(4)));
        const change = ((next - initialPrice) / initialPrice) * 100;
        setPriceChange(change);
        setPriceSeries((prevSeries) => {
          const source = prevSeries.length ? prevSeries : baseSeriesRef.current;
          if (!source.length) {
            return [{ timestamp: Date.now() / 1000, price: next }];
          }
          const updated = [...source];
          updated[updated.length - 1] = { ...updated[updated.length - 1], price: next };
          return updated;
        });
        return next;
      });
    }, 1000);
    return () => clearInterval(interval);
  }, [listing?.price_per_hour]);

  const currentPrice = displayPrice ?? listing?.price_per_hour ?? 0;

  if (!listing) {
    return (
      <main style={{ padding: "clamp(1rem, 4vw, 3rem)", background: "var(--bg)", minHeight: "100vh" }}>
        <Link href="/marketplace" style={{ color: "var(--muted)", textDecoration: "none", display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
          <span>←</span>
        </Link>
        <section className="panel" style={{ marginTop: "1.5rem" }}>
          {error ? error : "Loading listing..."}
        </section>
      </main>
    );
  }

  return (
    <main style={{ padding: "0", background: "var(--bg)", minHeight: "100vh" }}>
      <div style={{ padding: "1.5rem 2rem", borderBottom: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Link href="/marketplace" style={{ color: "var(--text)", textDecoration: "none", display: "inline-flex", alignItems: "center", gap: "0.5rem", fontSize: "1.1rem" }}>
          <span>←</span>
          <span style={{ fontWeight: 600 }}>{listing.name}</span>
        </Link>
        <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
          <button style={{ background: "transparent", border: "none", color: "var(--muted)", cursor: "pointer", fontSize: "1.2rem" }}>🔔</button>
          <button style={{ background: "transparent", border: "none", color: "var(--muted)", cursor: "pointer", fontSize: "1.2rem" }}>👤</button>
        </div>
      </div>

      <div style={{ padding: "2rem", display: "grid", gridTemplateColumns: "1fr 2fr", gap: "2rem" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: "1rem", marginBottom: "0.5rem" }}>
              <h1 style={{ fontSize: "3rem", fontWeight: 600 }}>${currentPrice.toFixed(2)}<span style={{ fontSize: "1.5rem", fontWeight: 400, color: "var(--muted)" }}>/hr</span></h1>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
              <span style={{ color: priceChange >= 0 ? "#4ade80" : "var(--danger)", fontSize: "0.9rem", fontWeight: 600 }}>
                {priceChange >= 0 ? "↗" : "↘"} {Math.abs(priceChange).toFixed(2)}% from last cycle
              </span>
              <span className="pill" style={{ fontSize: "0.7rem", padding: "0.25rem 0.6rem", textTransform: "uppercase", letterSpacing: "0.05em", borderColor: listing.availability === "Low" ? "var(--danger)" : "rgba(255,255,255,0.2)", color: listing.availability === "Low" ? "var(--danger)" : "var(--muted)" }}>
                {listing.availability} AVAILABILITY
              </span>
            </div>
          </div>

          <TradeControls listingName={listing.name} defaultPrice={currentPrice} />

          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "1rem" }}>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "0.5rem" }}>OWNED HOURS</p>
              <p style={{ fontSize: "1.8rem", fontWeight: 600 }}>{ownedHours.toFixed(1)}</p>
              <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>N/A Active Nodes</p>
            </div>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "0.5rem" }}>ORDER NOTIONAL</p>
              <p style={{ fontSize: "1.8rem", fontWeight: 600 }}>${(currentPrice * 50).toFixed(2)}</p>
              <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>Pending Execution</p>
            </div>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "0.5rem" }}>CASH AVAILABLE</p>
              <p style={{ fontSize: "1.8rem", fontWeight: 600 }}>{cash !== null ? `$${cash.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}` : "--"}</p>
              <p style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.25rem" }}>▲ UNIFIED FUNDS</p>
            </div>
          </div>

          <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
            <p style={{ fontSize: "0.8rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "1rem" }}>HARDWARE SPECS</p>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "var(--muted)", fontSize: "0.9rem" }}>VRAM</span>
                <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>{listing.vram}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "var(--muted)", fontSize: "0.9rem" }}>CUDA CORES</span>
                <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>{listing.cuda_cores ?? 10240}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "var(--muted)", fontSize: "0.9rem" }}>ARCHITECTURE</span>
                <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>{listing.architecture}</span>
              </div>
            </div>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
          {priceSeries.length > 0 && (
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
                <p style={{ fontSize: "0.8rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)" }}>PRICE HISTORY (24H)</p>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  {["1H", "1D", "1W", "ALL"].map((range) => (
                    <button
                      key={range}
                      onClick={() => setTimeRange(range as TimeRange)}
                      style={{
                        padding: "0.25rem 0.75rem",
                        borderRadius: "0.5rem",
                        border: "1px solid var(--border)",
                        background: timeRange === range ? "rgba(255,255,255,0.1)" : "transparent",
                        color: timeRange === range ? "var(--text)" : "var(--muted)",
                        fontSize: "0.75rem",
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      {range}
                    </button>
                  ))}
                </div>
              </div>
              <PriceHistoryChart data={priceSeries} />
            </div>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1.5rem" }}>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.9rem", fontWeight: 600, marginBottom: "1rem" }}>Security Status</p>
              <p style={{ fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>Encrypted Provisioning</p>
              <p style={{ fontSize: "0.75rem", color: "var(--muted)" }}>TMP 2.5 + Secure Boot Enabled</p>
            </div>

            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.9rem", fontWeight: 600, marginBottom: "1rem" }}>Instant Deployment</p>
              <p style={{ fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>&lt; 45s Setup Time</p>
              <p style={{ fontSize: "0.75rem", color: "var(--muted)" }}>Docker + Kubernetes Ready</p>
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1.5rem" }}>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "0.5rem" }}>24H VOLUME</p>
              <p style={{ fontSize: "1.8rem", fontWeight: 600 }}>{gflops.toFixed(1)}K GFLOPS</p>
            </div>
            <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
              <p style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)", marginBottom: "0.5rem" }}>NODE HEALTH</p>
              <p style={{ fontSize: "1.8rem", fontWeight: 600 }}>{nodeHealth.toFixed(2)}%</p>
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}
