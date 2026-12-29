import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "ProjectScout — Academic project discovery",
    template: "%s · ProjectScout",
  },
  description:
    "ProjectScout helps students discover verifiable academic projects, compare options, and plan learning roadmaps.",
  applicationName: "ProjectScout",
};

export const viewport: Viewport = {
  colorScheme: "dark",
  themeColor: "#050b16",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#050b16] font-sans text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
