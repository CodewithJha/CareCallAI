import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Voice Clinical Agent — Ops",
  description: "Live calls, reasoning traces, campaigns",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <main>
          <nav className="nav">
            <a href="/">Calls</a>
            <a href="/patients">Patients</a>
            <a href="/campaigns">Campaigns</a>
          </nav>
          {children}
        </main>
      </body>
    </html>
  );
}
