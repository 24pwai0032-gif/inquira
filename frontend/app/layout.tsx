import type { Metadata } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import "./globals.css";

// Fonts ship inside the `geist` package (next/font/local), so builds never
// depend on reaching Google Fonts. See docs/DECISIONS.md.

export const metadata: Metadata = {
  title: "Inquira",
  description:
    "Ask one question, get a report you can actually cite, and see exactly how the agents built it.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${GeistSans.variable} ${GeistMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
