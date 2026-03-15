"use client";

import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type PricePoint = {
  timestamp: number;
  price: number;
};

export function PriceHistoryChart({ data }: { data: PricePoint[] }) {
  if (!data.length) return null;
  return (
    <div style={{ height: 260 }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, left: 0, right: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="listingPrice" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#ffffff" stopOpacity={0.9} />
              <stop offset="95%" stopColor="#ffffff" stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis dataKey="timestamp" tickFormatter={(v) => new Date(v * 1000).getHours().toString()} stroke="#ffffff" tick={{ fill: "#f5f5f5" }} />
          <YAxis stroke="#ffffff" tick={{ fill: "#f5f5f5" }} />
          <Tooltip
            contentStyle={{ background: "#0f0f0f", border: "1px solid #2a2a2a", borderRadius: "0.75rem", color: "#f1f1f1" }}
            labelFormatter={(value) => new Date(Number(value) * 1000).toUTCString()}
            formatter={(value: number) => [`$${value.toFixed(2)}/hr`, "Price"]}
          />
          <Area type="monotone" dataKey="price" stroke="#ffffff" fill="url(#listingPrice)" strokeWidth={3} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
