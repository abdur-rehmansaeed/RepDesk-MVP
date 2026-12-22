import type { Metadata } from "next";

import { config } from "@/lib/config";

import "./globals.css";

export const metadata: Metadata = {
  title: config.appName,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
