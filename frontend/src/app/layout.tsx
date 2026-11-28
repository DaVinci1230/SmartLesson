import type { Metadata } from "next";
import { Inter, Playfair_Display } from "next/font/google";
import { BrandingProvider } from "@/lib/branding";
import "./globals.css";

// next/font downloads these at build time and serves them from this app --
// no runtime requests to a font CDN.

// Body / UI text: clean sans-serif, very legible at small sizes.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

// Headings / brand: bold serif with a true italic (login "Simplified.").
const playfair = Playfair_Display({
  subsets: ["latin"],
  weight: ["600", "700"],
  style: ["normal", "italic"],
  variable: "--font-display",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SmartLesson AI",
  description: "Exam preparation, review and printing — in one secure platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${playfair.variable}`}>
      <body className="min-h-screen bg-background font-sans text-foreground antialiased">
        <BrandingProvider>{children}</BrandingProvider>
      </body>
    </html>
  );
}
