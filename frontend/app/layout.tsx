import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { Lexend_Deca } from "next/font/google";
import { TerminalSidebar } from "./components/TerminalSidebar";

const lexend = Lexend_Deca({ subsets: ["latin"], weight: ["300", "400", "600", "700"] });

export const metadata: Metadata = {
  title: "Compute Alpha",
  description: "Trading intelligence for GPU compute",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className={lexend.className}>
        <div className="terminal-layout">
          <TerminalSidebar />
          <div className="terminal-main">
            {children}
          </div>
        </div>
      </body>
    </html>
  );
}
