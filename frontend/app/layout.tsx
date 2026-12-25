import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/public-sans";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "TenderScope",
  description: "Trouver et comprendre les marchés publics du BOAMP, sources à l'appui.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fr">
      <body className="bg-white font-sans text-ink antialiased">{children}</body>
    </html>
  );
}
