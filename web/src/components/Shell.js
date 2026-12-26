"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import TimeTravel from "@/components/TimeTravel";
import { clampStamp, withAsOf } from "@/lib/dates";

export default function Shell({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const asOf = clampStamp(searchParams.get("as_of"));
  const question = searchParams.get("q") || "";
  const landing = pathname === "/" || pathname === "/credits";

  function setAsOf(next) {
    router.replace(withAsOf(pathname, next, { q: question }));
  }

  if (landing) {
    return children;
  }

  return (
    <div className="desk">
      <header className="desk-bar">
        <Link href="/" className="brand">
          Gazette
        </Link>
        <nav className="desk-nav">
          <Link
            href={withAsOf("/ask", asOf, { q: question })}
            aria-current={pathname === "/ask" ? "page" : undefined}
          >
            Ask
          </Link>
          <Link
            href={withAsOf("/leaderboard", asOf)}
            aria-current={pathname === "/leaderboard" ? "page" : undefined}
          >
            Leaderboard
          </Link>
        </nav>
      </header>
      <figure className="desk-photo">
        <img
          src="/img/stadium.jpg"
          alt="Empty football stadium with red seats around a green pitch"
          width="1600"
          height="1200"
        />
      </figure>
      <TimeTravel asOf={asOf} onCommit={setAsOf} />
      <main className="desk-main">{children}</main>
    </div>
  );
}
