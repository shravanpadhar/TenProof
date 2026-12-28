import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import Script from "next/script";
import { SiteFooter, SiteHeader } from "@/components/Site";
import "./globals.css";

const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex-sans" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono" });

export const metadata: Metadata = {
  title: { default: "TenProof: filing answers with proof", template: "%s | TenProof" },
  description: "Ask about Apple, Microsoft or NVIDIA filings. Each number is matched to SEC data before you see it.",
};
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F4F7F9" },
    { media: "(prefers-color-scheme: dark)", color: "#0F1820" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`} suppressHydrationWarning>
      <body className="font-sans">
        <Script src="/theme.js" strategy="beforeInteractive" />
        <SiteHeader />
        <main id="main" className="mx-auto max-w-6xl px-4 pt-8 sm:px-6 sm:pt-10">{children}</main>
        <SiteFooter />
      </body>
    </html>
  );
}
