"use client";

import { useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type TradeControlsProps = {
  listingName: string;
  defaultPrice: number;
};

export function TradeControls({ listingName, defaultPrice }: TradeControlsProps) {
  const [hours, setHours] = useState<number>(188);
  const [action, setAction] = useState<"buy" | "sell" | "train">("buy");
  const [status, setStatus] = useState<string>("");
  const estimatedTotal = useMemo(() => hours * defaultPrice, [hours, defaultPrice]);
  const platformFee = useMemo(() => estimatedTotal * 0.002, [estimatedTotal]);

  const handleTrade = async () => {
    try {
      const res = await fetch(`${API_BASE}/orders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          listing_name: listingName,
          action,
          hours,
        }),
      });
      if (!res.ok) throw new Error("Order failed");
      const data = await res.json();
      setStatus(`${data.order_id}: ${data.action.toUpperCase()} ${data.hours}h @ $${data.price_per_hour}/h`);
    } catch (err) {
      console.error(err);
      setStatus("Order failed – ensure backend is running");
    }
  };

  return (
    <div style={{ background: "rgba(255,255,255,0.03)", padding: "1.5rem", borderRadius: "0.75rem", border: "1px solid var(--border)" }}>
      <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1.5rem" }}>
        {["buy", "sell", "train"].map((mode) => (
          <button
            key={mode}
            onClick={() => setAction(mode as "buy" | "sell" | "train")}
            style={{
              flex: 1,
              padding: "0.75rem",
              borderRadius: "0.5rem",
              border: "1px solid var(--border)",
              background: action === mode ? "rgba(255,255,255,0.15)" : "rgba(255,255,255,0.05)",
              color: "var(--text)",
              fontWeight: 600,
              fontSize: "0.85rem",
              textTransform: "uppercase",
              letterSpacing: "0.05em",
              cursor: "pointer",
              transition: "all 0.2s ease",
            }}
          >
            {mode}
          </button>
        ))}
      </div>

      <div style={{ marginBottom: "1.5rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.75rem" }}>
          <span style={{ fontSize: "0.8rem", textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--muted)" }}>HOURS</span>
          <span style={{ fontSize: "1.2rem", fontWeight: 600 }}>{hours}</span>
        </div>
        <input
          type="range"
          min="1"
          max="720"
          step="1"
          value={hours}
          onChange={(e) => setHours(Number(e.target.value))}
          style={{
            width: "100%",
            height: "6px",
            borderRadius: "3px",
            background: "rgba(255,255,255,0.1)",
            outline: "none",
            cursor: "pointer",
          }}
        />
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: "0.5rem", fontSize: "0.75rem", color: "var(--muted)" }}>
          <span>1h</span>
          <span>720h</span>
        </div>
      </div>

      <div style={{ background: "rgba(255,255,255,0.05)", padding: "1rem", borderRadius: "0.5rem", marginBottom: "1.5rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.5rem" }}>
          <span style={{ fontSize: "0.85rem", color: "var(--muted)" }}>Estimated Total</span>
          <span style={{ fontSize: "0.95rem", fontWeight: 600 }}>${estimatedTotal.toFixed(2)}</span>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span style={{ fontSize: "0.85rem", color: "var(--muted)" }}>Platform Fee (0.2%)</span>
          <span style={{ fontSize: "0.95rem", fontWeight: 600 }}>${platformFee.toFixed(2)}</span>
        </div>
      </div>

      <button
        onClick={handleTrade}
        style={{
          width: "100%",
          padding: "1rem",
          borderRadius: "0.5rem",
          border: "none",
          background: "var(--text)",
          color: "#050505",
          fontWeight: 600,
          fontSize: "0.95rem",
          textTransform: "uppercase",
          letterSpacing: "0.05em",
          cursor: "pointer",
          transition: "all 0.2s ease",
        }}
      >
        EXECUTE {action.toUpperCase()}
      </button>
      {status && <p style={{ fontSize: "0.85rem", color: "var(--accent)", marginTop: "1rem", textAlign: "center" }}>{status}</p>}
    </div>
  );
}
