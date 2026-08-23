import type { Metadata } from "next";
import type { ReactNode } from "react";

import { isStaticDemoMode } from "@/lib/demoMode";

import "./globals.css";

// The static-demo build (Milestone 6A-Free) is a frozen proof-of-concept
// snapshot, not a page meant to be indexed as a live monitoring service --
// see also public/robots.txt.
export const metadata: Metadata = {
  title: "HAYQ EarthPulse",
  description: "Environmental Intelligence for Armenia",
  ...(isStaticDemoMode() ? { robots: { index: false, follow: false } } : {}),
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
