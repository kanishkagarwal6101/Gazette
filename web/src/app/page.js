import Link from "next/link";

export default function LandingPage() {
  return (
    <>
      <nav className="site-nav" aria-label="Gazette">
        <Link href="/" className="brand" aria-current="page" rel="home">
          Gazette
        </Link>
        <Link href="/ask" className="nav-ask">
          Ask
        </Link>
        <Link href="/leaderboard" className="nav-board">
          Leaderboard
        </Link>
      </nav>

      <figure className="hero-photo">
        <img
          src="/img/stadium.jpg"
          alt="Empty football stadium with red seats around a green pitch"
          width="1600"
          height="1200"
          data-source="stand-in"
          data-subject="football stadium"
        />
      </figure>

      <section className="dispatch">
        <h1>Ask what the rumours are worth</h1>
        <p className="lead">
          Gazette answers a transfer question with cited claims and a probability for each rumour.
        </p>
        <p className="hero-action">
          <Link
            href="/ask?as_of=2026-08-15&q=What%E2%80%99s%20the%20latest%20on%20Manchester%20United%20midfield%20targets%3F"
            className="action-link"
          >
            Ask a question
          </Link>
        </p>

        <article className="dispatch-lead">
          <p className="sample-note">Sample briefing, 15 Aug 2026</p>
          <p>What’s the latest on Manchester United midfield targets?</p>
          <div className="rumour-mini">
            <article>
              <strong>Louis Page → Manchester United</strong>
              <div className="bar">
                <div className="bar-track">
                  <div className="bar-fill" style={{ width: "12.9%" }} />
                </div>
              </div>
              <span className="pct">13%</span>
              <p className="muted">The Guardian, 10 Aug 2026</p>
            </article>
            <article>
              <strong>Youri Tielemans → Manchester United</strong>
              <div className="bar">
                <div className="bar-track">
                  <div className="bar-fill" style={{ width: "11.4%" }} />
                </div>
              </div>
              <span className="pct">11%</span>
              <p className="muted">The Guardian, 13 Jul 2026</p>
            </article>
          </div>
        </article>

        <div className="dispatch-side">
          <figure className="side-photo">
            <img
              src="/img/newsprint.jpg"
              alt="Close stack of folded newsprint pages"
              width="1200"
              height="898"
              data-source="stand-in"
              data-subject="newsprint"
            />
          </figure>
          <article className="side-story">
            <h2>Rewind the clock</h2>
            <p>Set a past date and the answer uses only claims published by then.</p>
          </article>
          <article className="side-story">
            <h2>See who was right</h2>
            <p>The leaderboard ranks sources by resolved bids and agreements.</p>
          </article>
        </div>
      </section>

      <div className="flow">
        <section className="split">
          <h2>A briefing you can check</h2>
          <p>
            Each rumour keeps the player, the destination, the computed probability, and the claims
            behind it.
          </p>
        </section>

        <section className="split">
          <figure className="photo-block">
            <img
              src="/img/pitch.jpg"
              alt="Empty grass football pitch with a red corner flag"
              width="1600"
              height="1200"
              data-source="stand-in"
              data-subject="football pitch"
            />
          </figure>
          <div>
            <div className="sheet">
              <p className="sample-note">Sample clock, 15 Aug 2026</p>
              <div className="clock-rail" aria-hidden="true">
                <div className="window" style={{ left: "15%", width: "85%" }} />
                <div className="mark" style={{ left: "82%" }} />
              </div>
              <p>1 Jun 2026 to 1 Sep 2026. The mark is 15 Aug 2026.</p>
            </div>
            <h2>The clock stays on the date you set</h2>
            <p>Claims published after that date stay out of the answer.</p>
            <p style={{ marginTop: "1rem" }}>
              <Link
                href="/ask?as_of=2026-08-15&q=What%E2%80%99s%20the%20latest%20on%20Manchester%20United%20midfield%20targets%3F"
                className="action-link"
              >
                Open that date
              </Link>
            </p>
          </div>
        </section>

        <section className="split reverse">
          <div>
            <h2>Every claim keeps its source</h2>
            <div className="records">
              <article>
                <p className="muted">The Guardian · 13 Jul 2026 · talks</p>
                <p>
                  “Manchester United are closing in on the signing of Youri Tielemans from Aston Villa
                  after their move for Atalanta midfielder Ederson stalled.”
                </p>
              </article>
              <article>
                <p className="muted">The Guardian · 2 Jun 2026 · agreed</p>
                <p>
                  “Manchester United have reached an agreement with Atalanta to sign Éderson for an
                  initial €40.5m (£35m), with the midfielder set to be the first signing of Michael
                  Carrick’s tenure”
                </p>
              </article>
            </div>
          </div>
          <figure className="photo-block">
            <img
              src="/img/reader.jpg"
              alt="Person holding an open newspaper in front of their face"
              width="1600"
              height="1068"
              data-source="stand-in"
              data-subject="newspaper"
            />
          </figure>
        </section>

        <section className="close-up">
          <figure className="photo-wide">
            <img
              src="/img/newspapers.jpg"
              alt="Stack of folded newspapers on a grey surface"
              width="1600"
              height="1066"
              data-source="stand-in"
              data-subject="newspapers"
            />
          </figure>
          <div className="close-up-copy">
            <div className="sheet">
              <p className="sample-note">Sample, 1 Oct 2026</p>
              <p>The best evidence is too old to answer.</p>
            </div>
            <div>
              <h2>Gazette can refuse the question</h2>
              <p>It abstains when no matching claim exists, or when the newest one is older than 14 days.</p>
            </div>
          </div>
        </section>

        <section>
          <h2>Sources ranked by their record</h2>
          <figure className="figure" data-picture>
            <figcaption>Reliability after the winter and summer 2026 windows, with the uncertainty band.</figcaption>
            <div className="stack">
              <div>
                <div className="clock-row">
                  <strong>The Guardian</strong>
                  <span>56% · 127 hits · 98 misses</span>
                </div>
                <div className="range">
                  <div className="range-band" style={{ left: "51%", width: "11%" }} />
                  <div className="range-mark" style={{ left: "56%" }} />
                </div>
                <p className="muted">Uncertainty 51% to 62%</p>
              </div>
              <div>
                <div className="clock-row">
                  <strong>BBC Sport</strong>
                  <span>50% · no scored claims yet</span>
                </div>
                <div className="range">
                  <div className="range-band" style={{ left: "3%", width: "94%" }} />
                  <div className="range-mark" style={{ left: "50%" }} />
                </div>
                <p className="muted">Uncertainty 3% to 97%</p>
              </div>
            </div>
          </figure>
        </section>

        <section className="split">
          <figure className="figure" data-picture>
            <figcaption>Summer 2026 replay. Lower Brier score is better.</figcaption>
            <div className="brier">
              <div className="brier-row">
                <span>Gazette</span>
                <div className="brier-track">
                  <div className="brier-fill accent" style={{ width: "73%" }} />
                </div>
                <strong>0.2229</strong>
              </div>
              <div className="brier-row">
                <span>Flat 30% guess</span>
                <div className="brier-track">
                  <div className="brier-fill" style={{ width: "100%" }} />
                </div>
                <strong>0.3046</strong>
              </div>
            </div>
          </figure>
          <p>The probabilities come from claim stage, source reliability, and recency. The model writes the prose around those numbers.</p>
        </section>

        <section className="split">
          <div className="sheet">
            <p>What’s the latest on Manchester United midfield targets?</p>
          </div>
          <div className="stack">
            <p>Ask that question, then move the clock and ask it again.</p>
            <Link
              href="/ask?as_of=2026-08-15&q=What%E2%80%99s%20the%20latest%20on%20Manchester%20United%20midfield%20targets%3F"
              className="action-link"
            >
              Ask a question
            </Link>
          </div>
        </section>
      </div>

      <footer className="site-footer">
        <p>Gazette records transfer claims and scores the sources that made them.</p>
        <p>
          Photographs via Wikimedia Commons. <Link href="/credits">Photo credits</Link>
        </p>
      </footer>
    </>
  );
}
