"use client";

import Link from "next/link";

const navLinks = [
  { label: "Dashboard", href: "#overview" },
  { label: "Market", href: "/marketplace" },
  { label: "Portfolio", href: "/portfolio" },
  { label: "Trade Tape", href: "/exchange" },
  { label: "Schedule", href: "/schedule" },
  { label: "Signals", href: "#signals" },
];

export function TerminalSidebar() {
  return (
    <aside className="terminal-nav">
      <div className="terminal-logo">
        GPU TRADE
        <span>PRO TERMINAL</span>
      </div>
      <nav>
        {navLinks.map((link) => (
          <Link key={link.href} href={link.href}>
            {link.label}
          </Link>
        ))}
      </nav>
      <div className="terminal-user">
        <strong>Terminal User</strong>
        <p className="muted">Session active</p>
      </div>
    </aside>
  );
}
