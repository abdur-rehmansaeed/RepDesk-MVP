import type { Metadata } from "next";
import { Archivo } from "next/font/google";

import { config } from "@/lib/config";
import { THEME_SCRIPT } from "@/lib/theme";

import "./globals.css";

// Downloaded while building, then served by the app itself.
const archivo = Archivo({ subsets: ["latin"], variable: "--font-archivo" });

export const metadata: Metadata = {
  title: config.appName,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The script below sets data-theme before React starts, so React must not mind the difference.
    <html lang="en" className={archivo.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
