"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import BriefingText from "@/components/BriefingText";
import RumourCard from "@/components/RumourCard";
import { askQuestion } from "@/lib/api";
import { clampStamp, formatDay, withAsOf } from "@/lib/dates";

const EXAMPLES = [
  "What’s the latest on Manchester United midfield targets?",
  "Is there a deal for Youri Tielemans?",
  "Who is Chelsea linked with?",
];

function AskBody({ asOf, initialQuestion }) {
  const router = useRouter();
  const [question, setQuestion] = useState(initialQuestion || EXAMPLES[0]);
  const [asked, setAsked] = useState(initialQuestion);
  const [requestId, setRequestId] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [settledKey, setSettledKey] = useState("");
  const requestKey = asked ? `${asked}|${asOf}|${requestId}` : "";
  const loading = Boolean(requestKey) && settledKey !== requestKey;

  useEffect(() => {
    if (!asked) {
      return undefined;
    }
    let cancelled = false;
    const key = `${asked}|${asOf}|${requestId}`;
    askQuestion(asked, asOf)
      .then((payload) => {
        if (!cancelled) {
          setResult(payload);
          setError("");
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setResult(null);
          setError(err.message || "The question request failed.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setSettledKey(key);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [asked, asOf, requestId]);

  function submit(nextQuestion) {
    const trimmed = nextQuestion.trim();
    if (!trimmed) {
      return;
    }
    setQuestion(trimmed);
    setAsked(trimmed);
    setRequestId((value) => value + 1);
    setError("");
    router.replace(withAsOf("/ask", asOf, { q: trimmed }));
  }

  return (
    <div className="ask-grid">
      <div>
        <h1>Ask a transfer question</h1>
        <p className="muted">Answers use claims published by {formatDay(asOf)}.</p>
      </div>

      <form
        className="ask-form"
        onSubmit={(event) => {
          event.preventDefault();
          submit(question);
        }}
      >
        <label htmlFor="question">Question</label>
        <textarea
          id="question"
          rows={3}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <div className="examples">
          {EXAMPLES.map((example) => (
            <button key={example} type="button" onClick={() => submit(example)}>
              {example}
            </button>
          ))}
        </div>
        <button type="submit" className="button" disabled={loading || !question.trim()}>
          {loading ? "Asking…" : "Ask question"}
        </button>
      </form>

      <section className="answer">
        {loading ? <p className="muted">Checking claims published by {formatDay(asOf)}…</p> : null}

        {error ? (
          <div className="sheet">
            <p>{error}</p>
            <button type="button" className="button" onClick={() => submit(asked || question)}>
              Retry question
            </button>
          </div>
        ) : null}

        {result && !loading ? (
          <>
            <p className="muted">Answered as of {formatDay(asOf)}.</p>
            {result.abstained ? (
              <div className="sheet">
                <h2>
                  {result.reason === "stale"
                    ? "The best evidence is too old to answer."
                    : "The evidence is too thin to answer."}
                </h2>
                <p>{result.briefing}</p>
              </div>
            ) : (
              <>
                <BriefingText text={result.briefing} />
                <div className="stack">
                  {result.rumours.map((rumour) => (
                    <RumourCard
                      key={`${rumour.player}-${rumour.to_club}`}
                      rumour={rumour}
                      asOf={asOf}
                    />
                  ))}
                </div>
              </>
            )}
          </>
        ) : null}
      </section>
    </div>
  );
}

export default function AskPage() {
  const searchParams = useSearchParams();
  const asOf = clampStamp(searchParams.get("as_of"));
  const initialQuestion = (searchParams.get("q") || "").trim();
  return <AskBody key={initialQuestion} asOf={asOf} initialQuestion={initialQuestion} />;
}
