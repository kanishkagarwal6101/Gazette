import { Suspense } from "react";
import Shell from "@/components/Shell";
import "./figtree.css";
import "./globals.css";

export const metadata = {
  title: "Gazette",
  description: "Cited football transfer briefings, with a clock you can rewind.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <Suspense fallback={<p className="desk-main">Loading Gazette…</p>}>
          <Shell>{children}</Shell>
        </Suspense>
      </body>
    </html>
  );
}
