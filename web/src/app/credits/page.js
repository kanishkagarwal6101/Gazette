import Link from "next/link";

const CREDITS = [
  {
    file: "Empty football stadium",
    author: "KENNPEZU",
    licence: "CC0",
    href: "https://commons.wikimedia.org/wiki/File:Kashima_Soccer_Stadium_Interior_View.jpg",
  },
  {
    file: "Football pitch with a corner flag",
    author: "Mx. Granger",
    licence: "CC0",
    href: "https://commons.wikimedia.org/wiki/File:Soccer_field_at_Manchester_Meadows.jpg",
  },
  {
    file: "Person reading a newspaper",
    author: "Roman Kraft",
    licence: "CC0",
    href: "https://commons.wikimedia.org/wiki/File:Person_reading_a_newspaper_(Unsplash).jpg",
  },
  {
    file: "Stack of folded newspapers",
    author: "cottonbro studio",
    licence: "CC0",
    href: "https://commons.wikimedia.org/wiki/File:Newspapers2.jpg",
  },
  {
    file: "Newsprint stack",
    author: "dfinnecy",
    licence: "CC BY-SA 2.0",
    href: "https://commons.wikimedia.org/wiki/File:Newsprint.jpg",
  },
];

export default function CreditsPage() {
  return (
    <>
      <nav className="site-nav" aria-label="Gazette">
        <Link href="/" className="brand" rel="home">
          Gazette
        </Link>
        <Link href="/ask" className="nav-ask">
          Ask
        </Link>
        <Link href="/leaderboard" className="nav-board">
          Leaderboard
        </Link>
      </nav>
      <main className="desk-main stack">
        <h1>Photo credits</h1>
        <p>These photographs stand in for the football and newspaper subjects on Gazette.</p>
        <ul className="stack" style={{ paddingLeft: "1.2rem" }}>
          {CREDITS.map((item) => (
            <li key={item.href}>
              {item.file}. {item.author}. {item.licence}.{" "}
              <a href={item.href} target="_blank" rel="noreferrer">
                Source
              </a>
            </li>
          ))}
        </ul>
      </main>
    </>
  );
}
