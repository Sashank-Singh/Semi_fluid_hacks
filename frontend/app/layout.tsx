import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { Lexend_Deca } from "next/font/google";

const lexend = Lexend_Deca({ subsets: ["latin"], weight: ["300", "400", "600", "700"] });

export const metadata: Metadata = {
  title: "Compute Alpha",
  description: "Trading desk for GPU capacity with a dedicated scheduler workspace",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className={lexend.className}>{children}</body>
    </html>
  );
}
