import type { Metadata, Viewport } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";

import { AppProviders } from "@/components/providers/app-providers";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "ProjectScout — Find your student project",
    template: "%s · ProjectScout",
  },
  description:
    "ProjectScout helps students find real projects from GitHub, arXiv, and Hugging Face that fit their skills, goals, and time — with links back to where each project came from.",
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
