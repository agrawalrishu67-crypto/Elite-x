import "@fontsource-variable/archivo/standard.css";
import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Shell } from "@/components/Shell";

export const metadata: Metadata = { title: "ELITE-X", description: "XAUUSD chart intelligence for learning and analysis" };
export const viewport: Viewport = { themeColor: "#000000", width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><Shell>{children}</Shell></body></html>;
}
