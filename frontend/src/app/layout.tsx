import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: {
    default: "LocalizeHub — Your Games. Every Language.",
    template: "%s · LocalizeHub",
  },
  description:
    "Localize video games faster with AI-powered translation workflows. Import game strings, translate with your AI provider, review, run QA, and export in the original format. Arabic localization built in.",
  applicationName: "LocalizeHub",
};

export const viewport: Viewport = {
  themeColor: "#09090b",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
