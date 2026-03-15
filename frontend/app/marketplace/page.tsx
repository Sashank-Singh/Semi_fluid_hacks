"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

interface GpuListing {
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
}

export default function MarketplacePage() {
  const [marketplace, setMarketplace] = useState<GpuListing[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchMarketplace = async () => {
      try {
        const res = await fetch(`${API_BASE}/gpu-marketplace`);
        if (!res.ok) throw new Error("Failed to fetch marketplace");
        const data = await res.json();
        setMarketplace(data);
      } catch (err) {
        console.error(err);
        setError("Failed to load marketplace");
      }
    };
    fetchMarketplace();
  }, []);

  return (
    <>
        <header className="terminal-header">
          <div>
            <p className="section-title">Marketplace Inventory</p>
            <h1 className="hero-title">GPU Compute Listings</h1>
            <p className="muted" style={{ maxWidth: "38rem" }}>
              High-density compute liquidity. Real-time availability for enterprise-grade GPU clusters and edge consumer units.
            </p>
          </div>
        </header>

        {error && (
          <section className="panel" style={{ borderColor: "var(--danger)", color: "var(--danger)", padding: "1rem", borderRadius: "1rem" }}>
            {error}
          </section>
        )}

        <section className="panel">
          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "1rem" }}>
            {marketplace.map((listing) => (
              <article
                key={`${listing.segment}-${listing.name}`}
                className="panel soft"
                style={{
                  padding: "1.25rem",
                  cursor: "pointer",
                  background: "linear-gradient(135deg, rgba(255,255,255,0.05), rgba(255,255,255,0.01))",
                  borderColor: "rgba(255,255,255,0.08)",
                }}
                onClick={() => window.location.href = `/marketplace/${listing.slug}`}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                  <div>
                    <p style={{ color: "var(--muted)", fontSize: "0.7rem", letterSpacing: "0.12em", textTransform: "uppercase" }}>{listing.segment}</p>
                    <span style={{ fontSize: "1.3rem", fontWeight: 600 }}>{listing.name}</span>
                  </div>
                  <span className="pill" style={{
                    borderColor: "rgba(255,255,255,0.15)",
                    color: listing.availability === "Low" ? "var(--danger)" : listing.availability === "Med" ? "var(--accent)" : "var(--muted)",
                    fontSize: "0.75rem",
                  }}>
                    {listing.availability}
                  </span>
                </div>
                <p className="muted" style={{ fontSize: "0.85rem", marginTop: "0.15rem" }}>{listing.architecture} · {listing.vram} · {listing.gpu_count} GPUs</p>
                <div style={{ marginTop: "0.75rem", display: "flex", alignItems: "baseline", gap: "0.4rem" }}>
                  <p style={{ fontSize: "2rem", fontWeight: 600 }}>${listing.price_per_hour.toFixed(2)}</p>
                  <span className="muted" style={{ fontSize: "0.85rem" }}>/hr</span>
                </div>
                <p className="muted" style={{ fontSize: "0.8rem" }}>
                  Range ${listing.price_range_low.toFixed(2)} – ${listing.price_range_high.toFixed(2)}
                </p>
                <div style={{ display: "flex", gap: "0.5rem", marginTop: "1rem", flexWrap: "wrap" }}>
                  <button className="pill" style={{ borderColor: "var(--border)", background: "transparent" }}>
                    Buy
                  </button>
                  <button className="pill" style={{ borderColor: "var(--border)", background: "transparent" }}>
                    Sell
                  </button>
                  <button className="pill" style={{ borderColor: "var(--border)", background: "transparent" }}>
                    Trade
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
    </>
  );
}
