import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TransNovel Search",
  description: "Korean web search stage for matching noisy novel titles.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko" suppressHydrationWarning className="h-full antialiased">
      <body suppressHydrationWarning className="min-h-full flex flex-col">
        {children}
      </body>
    </html>
  );
}
