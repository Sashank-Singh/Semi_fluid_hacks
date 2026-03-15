"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type ExchangeOffer = {
  offer_id: string;
  owner: string;
  listing_slug: string;
  listing_name: string;
  hours: number;
  price_per_hour: number;
  status: string;
  created_at: number;
};

type ListingSummary = {
  slug: string;
  name: string;
  architecture: string;
  availability: "High" | "Med" | "Low";
  vram: string;
  price_per_hour: number;
};

export default function ExchangePage() {
  const [offers, setOffers] = useState<ExchangeOffer[]>([]);
  const [listings, setListings] = useState<ListingSummary[]>([]);
  const [form, setForm] = useState({ owner: "DeskNine", listing_slug: "", hours: "50", price_per_hour: "1.00" });
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<string>("");

  const loadOffers = async () => {
    try {
      const res = await fetch(`${API_BASE}/exchange/offers`);
      if (!res.ok) throw new Error("Failed to load offers");
      const data = await res.json();
      setOffers(data);
    } catch (err) {
      console.error(err);
      setStatus("Unable to load offers");
    }
  };

  const loadListings = async () => {
    try {
      const res = await fetch(`${API_BASE}/gpu-marketplace`);
      if (!res.ok) return;
      const data = await res.json();
      setListings(
        data.map((item: any) => ({
          slug: item.slug,
          name: item.name,
          architecture: item.architecture,
          availability: item.availability,
          vram: item.vram,
          price_per_hour: item.price_per_hour,
        }))
      );
      if (!form.listing_slug && data[0]) {
        setForm((prev) => ({ ...prev, listing_slug: data[0].slug }));
      }
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadOffers();
    loadListings();
    const interval = setInterval(loadOffers, 10_000);
    return () => clearInterval(interval);
  }, []);

  const handleFill = async (offerId: string) => {
    try {
      setLoading(true);
      const res = await fetch(`${API_BASE}/exchange/offers/${offerId}/fill`, { method: "POST" });
      if (!res.ok) throw new Error("Fill failed");
      setStatus(`Filled ${offerId}`);
      await loadOffers();
    } catch (err) {
      console.error(err);
      setStatus("Fill failed – ensure backend is running");
    } finally {
      setLoading(false);
    }
  };

  const handleCreate = async () => {
    try {
      setLoading(true);
      const res = await fetch(`${API_BASE}/exchange/offers`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          owner: form.owner,
          listing_slug: form.listing_slug,
          hours: Number(form.hours) || 0,
          price_per_hour: Number(form.price_per_hour) || 0,
        }),
      });
      if (!res.ok) throw new Error("Create failed");
      setStatus("Offer listed");
      await loadOffers();
    } catch (err) {
      console.error(err);
      setStatus("Unable to create offer");
    } finally {
      setLoading(false);
    }
  };

  const selectedListing = useMemo(() => listings.find((l) => l.slug === form.listing_slug) ?? listings[0] ?? null, [listings, form.listing_slug]);

  const heroListing = useMemo(() => selectedListing ?? listings[0] ?? null, [selectedListing, listings]);

  const openOffers = useMemo(() => offers.filter((offer) => offer.status === "open"), [offers]);
  const totalHours = useMemo(() => openOffers.reduce((sum, offer) => sum + offer.hours, 0), [openOffers]);
  const totalNotional = useMemo(() => openOffers.reduce((sum, offer) => sum + offer.hours * offer.price_per_hour, 0), [openOffers]);
  const avgPrice = openOffers.length ? totalNotional / totalHours : 0;

  const formatNumber = (value: number, suffix = "") =>
    `${value >= 1_000 ? `${(value / 1_000).toFixed(1)}K` : value.toFixed(0)}${suffix}`;

  return (
    <>
        <header className="terminal-header" style={{ alignItems: "flex-end" }}>
          <div>
            <p className="section-title">Marketplace Inventory</p>
            <h1 className="hero-title">{heroListing ? heroListing.name : "Loading cards"}</h1>
            <p className="muted" style={{ maxWidth: "36rem" }}>
              High-density compute liquidity. Real-time availability for enterprise-grade GPU clusters and edge consumer units.
            </p>
            <div className="hero-meta" style={{ marginTop: "1rem" }}>
              <span className="pill">Global supply {formatNumber(totalHours, "h")}</span>
              <span className="pill" style={{ color: "var(--accent)" }}>Market status · ACTIVE</span>
              <span className="pill" style={{ color: "var(--muted)" }}>{offers.length} total offers</span>
            </div>
          </div>
          {heroListing && (
            <div style={{ textAlign: "right" }}>
              <p className="muted" style={{ textTransform: "uppercase", letterSpacing: "0.08em", fontSize: "0.75rem" }}>Reference Card</p>
              <p className="hero-price">${heroListing.price_per_hour.toFixed(2)}<span style={{ fontSize: "1rem" }}>/hr</span></p>
              <p className="muted">{heroListing.architecture} · {heroListing.vram}</p>
            </div>
          )}
        </header>

        <section className="panel" style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {[
                "All Units",
                "H-Series",
                "B-Series",
                "RTX-Consumer",
              ].map((label) => (
                <button key={label} className="pill" style={{ borderColor: "var(--border)", background: label === "All Units" ? "rgba(255,255,255,0.08)" : "transparent", color: "var(--text)" }}>
                  {label}
                </button>
              ))}
            </div>
            <button className="pill" style={{ borderColor: "var(--border)", background: "transparent" }}>Sort by price</button>
          </div>
          <div className="terminal-split">
            <article className="panel soft" style={{ background: "var(--surface-alt)", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              <p className="muted" style={{ textTransform: "uppercase", letterSpacing: "0.08em", fontSize: "0.75rem" }}>Post an offer</p>
              <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
                <label style={{ fontSize: "0.9rem", flex: "1 1 140px" }}>
                  Owner
                  <input
                    value={form.owner}
                    onChange={(e) => setForm((prev) => ({ ...prev, owner: e.target.value }))}
                    style={{
                      marginTop: "0.35rem",
                      width: "100%",
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "0.6rem",
                      color: "var(--text)",
                      padding: "0.5rem 0.7rem",
                    }}
                  />
                </label>
                <label style={{ fontSize: "0.9rem", flex: "1 1 180px" }}>
                  Listing
                  <select
                    value={form.listing_slug}
                    onChange={(e) => setForm((prev) => ({ ...prev, listing_slug: e.target.value }))}
                    style={{
                      marginTop: "0.35rem",
                      width: "100%",
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "0.6rem",
                      color: "var(--text)",
                      padding: "0.5rem 0.7rem",
                    }}
                  >
                    {listings.map((listing) => (
                      <option key={listing.slug} value={listing.slug}>
                        {listing.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label style={{ fontSize: "0.9rem", flex: "1 1 120px" }}>
                  Hours
                  <input
                    type="number"
                    min="1"
                    step="1"
                    value={form.hours}
                    onChange={(e) => setForm((prev) => ({ ...prev, hours: e.target.value }))}
                    style={{
                      marginTop: "0.35rem",
                      width: "100%",
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "0.6rem",
                      color: "var(--text)",
                      padding: "0.5rem 0.7rem",
                    }}
                  />
                </label>
                <label style={{ fontSize: "0.9rem", flex: "1 1 140px" }}>
                  Price ($/hr)
                  <input
                    type="number"
                    min="0.01"
                    step="0.01"
                    value={form.price_per_hour}
                    onChange={(e) => setForm((prev) => ({ ...prev, price_per_hour: e.target.value }))}
                    style={{
                      marginTop: "0.35rem",
                      width: "100%",
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "0.6rem",
                      color: "var(--text)",
                      padding: "0.5rem 0.7rem",
                    }}
                  />
                </label>
              </div>
              <button
                onClick={handleCreate}
                disabled={loading || !form.listing_slug}
                className="btn btn-primary"
                style={{ alignSelf: "flex-start" }}
              >
                List {selectedListing?.name || "card"}
              </button>
              {status && <p className="muted">{status}</p>}
            </article>
            <article className="panel soft" style={{ background: "var(--surface-alt)", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
              <p className="muted" style={{ textTransform: "uppercase", letterSpacing: "0.08em", fontSize: "0.75rem" }}>Desk snapshot</p>
              <div className="stat-grid">
                <div className="stat-card">
                  <p className="muted">Total market vol</p>
                  <p className="kpi-value">${totalNotional.toFixed(1)}K</p>
                </div>
                <div className="stat-card">
                  <p className="muted">Active offers</p>
                  <p className="kpi-value">{openOffers.length.toFixed(0)}</p>
                </div>
                <div className="stat-card">
                  <p className="muted">Avg price</p>
                  <p className="kpi-value">${avgPrice.toFixed(2)}</p>
                </div>
                <div className="stat-card">
                  <p className="muted">Total hours</p>
                  <p className="kpi-value">{totalHours.toFixed(0)}h</p>
                </div>
              </div>
            </article>
          </div>
        </section>

        <section className="panel" style={{ background: "var(--surface)", display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "1.2rem" }}>
            {offers.map((offer) => (
              <article
                key={offer.offer_id}
                className="panel soft"
                style={{
                  padding: "1.1rem",
                  background: "linear-gradient(145deg, rgba(255,255,255,0.04), rgba(255,255,255,0.01))",
                  borderColor: "rgba(255,255,255,0.08)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.5rem",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                  <span className="pill" style={{ borderColor: "var(--border)", color: offer.status === "open" ? "var(--danger)" : "var(--muted)", fontSize: "0.7rem" }}>
                    {offer.status.toUpperCase()}
                  </span>
                  <p className="muted" style={{ fontSize: "0.75rem" }}>#{offer.offer_id.slice(-4)}</p>
                </div>
                <h3 style={{ fontSize: "1.3rem" }}>{offer.listing_name}</h3>
                <p className="muted" style={{ fontSize: "0.85rem" }}>{offer.hours.toFixed(0)} hours · ${offer.price_per_hour.toFixed(2)}/hr</p>
                <button
                  className="btn"
                  onClick={() => handleFill(offer.offer_id)}
                  disabled={offer.status !== "open" || loading}
                  style={{
                    background: offer.status === "open" ? "var(--text)" : "transparent",
                    color: offer.status === "open" ? "#050505" : "var(--muted)",
                    borderColor: offer.status === "open" ? "transparent" : "var(--border)",
                  }}
                >
                  Fill offer
                </button>
              </article>
            ))}
          </div>
        </section>
    </>
  );
}
