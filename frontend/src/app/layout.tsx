import type { Metadata, Viewport } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";

import { AppProviders } from "@/components/providers/app-providers";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "ProjectScout — Academic project discovery",
    template: "%s · ProjectScout",
  },
  description:
    "ProjectScout helps students choose academic projects with a precise profile, verified sources, explainable matches, and evidence-grounded roadmaps.",
  applicationName: "ProjectScout",
  keywords: [
    "academic projects",
    "student project discovery",
    "research projects",
    "learning roadmap",
  ],
};

export const viewport: Viewport = {
  colorScheme: "dark",
  themeColor: "#030711",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${GeistSans.variable} ${GeistMono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-screen font-sans text-slate-100 antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
