import type { Metadata } from "next";
import { Archivo } from "next/font/google";

import { config } from "@/lib/config";

import "./globals.css";

// Downloaded while building, then served by the app itself.
const archivo = Archivo({ subsets: ["latin"], variable: "--font-archivo" });

export const metadata: Metadata = {
  title: config.appName,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={archivo.variable}>
      <body>{children}</body>
    </html>
  );
}
