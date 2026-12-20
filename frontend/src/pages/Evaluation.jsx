import { useEffect, useState } from "react";
import {
  EvaluationUnavailableError,
  fetchBenchmark,
  fetchEvaluationResults,
  runEvaluation,
} from "../lib/evaluation";
import "./Documents.css";
import "./Evaluation.css";

const MODES = [
  { key: "semantic", label: "Semantic (FAISS)" },
  { key: "keyword", label: "Keyword (BM25)" },
  { key: "hybrid", label: "Hybrid + rerank" },
];

const RETRIEVAL_METRICS = [
  { key: "hit_rate", label: "Hit rate", help: "Questions with a right page in the top results" },
  { key: "mrr", label: "MRR", help: "Mean reciprocal rank: 1.0 means the right page is always first" },
  { key: "recall", label: "Page recall", help: "Share of the expected pages found in the top results" },
];

const pct = (value) => (value === null || value === undefined ? "–" : `${Math.round(value * 100)}%`);
const num = (value) => (value === null || value === undefined ? "–" : value.toFixed(2));
const formatMetric = (key, value) => (key === "mrr" ? num(value) : pct(value));
const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : "");

function StatTile({ label, value, help }) {
  return (
    <div className="eval-tile" title={help}>
      <span className="eval-tile__value">{value}</span>
      <span className="eval-tile__label">{label}</span>
      {help && <span className="eval-tile__help">{help}</span>}
    </div>
  );
}

function RetrievalChart({ retrieval, topK }) {
  return (
    <div className="eval-chart">
      <div className="eval-legend" aria-hidden="true">
        {MODES.map((mode, i) => (
          <span key={mode.key} className="eval-legend__item">
            <span className={`eval-swatch eval-series-${i + 1}`} />
            {mode.label}
          </span>
        ))}
      </div>
      {RETRIEVAL_METRICS.map((metric) => (
        <div className="eval-chart__group" key={metric.key}>
          <div className="eval-chart__group-label">
            {metric.label} <span>@{topK}</span>
          </div>
          {MODES.map((mode, i) => {
            const value = retrieval?.[mode.key]?.[metric.key] ?? 0;
            const text = formatMetric(metric.key, retrieval?.[mode.key]?.[metric.key]);
            return (
              <div
                className="eval-bar"
                key={mode.key}
                title={`${mode.label} · ${metric.label}: ${text}`}
              >
                <span className="eval-bar__name">{mode.label}</span>
                <span className="eval-bar__track">
                  <span
                    className={`eval-bar__fill eval-series-${i + 1}`}
                    style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }}
                  />
                </span>
                <span className="eval-bar__value">{text}</span>
              </div>
            );
          })}
        </div>
      ))}

      <table className="eval-table eval-table--compact">
        <caption>Retrieval numbers as a table</caption>
        <thead>
          <tr>
            <th scope="col">Method</th>
            {RETRIEVAL_METRICS.map((m) => (
              <th scope="col" key={m.key}>{m.label}</th>
            ))}
            <th scope="col">Avg search time</th>
          </tr>
        </thead>
        <tbody>
          {MODES.map((mode) => (
            <tr key={mode.key}>
              <th scope="row">{mode.label}</th>
              {RETRIEVAL_METRICS.map((m) => (
                <td key={m.key}>{formatMetric(m.key, retrieval?.[mode.key]?.[m.key])}</td>
              ))}
              <td>
                {retrieval?.[mode.key]?.avg_ms != null ? `${retrieval[mode.key].avg_ms.toFixed(1)} ms` : "–"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Mark({ ok }) {
  if (ok === null || ok === undefined) return <span className="eval-mark eval-mark--na">n/a</span>;
  return ok ? (
    <span className="eval-mark eval-mark--ok">✓ Yes</span>
  ) : (
    <span className="eval-mark eval-mark--bad">✗ No</span>
  );
}

function CaseTable({ results }) {
  return (
    <div className="eval-table-wrap">
      <table className="eval-table">
        <thead>
          <tr>
            <th scope="col">Question</th>
            <th scope="col">Right page</th>
            {MODES.map((m) => (
              <th scope="col" key={m.key}>{m.label} pages</th>
            ))}
            <th scope="col">Answer correct</th>
          </tr>
        </thead>
        <tbody>
          {results.map((row) => (
            <tr key={row.id}>
              <td className="eval-table__question">
                {row.question}
                {row.error && <div className="eval-error">Error: {row.error}</div>}
                {row.answer && (
                  <details>
                    <summary>Answer</summary>
                    <p>{row.answer.text}</p>
                    {row.answer.keywords_missing?.length > 0 && (
                      <p className="eval-muted">Missing: {row.answer.keywords_missing.join(", ")}</p>
                    )}
                  </details>
                )}
              </td>
              <td>{row.answerable ? row.expected_pages.join(", ") : <em>Not in document</em>}</td>
              {MODES.map((m) => {
                const r = row.retrieval?.[m.key];
                if (!r) return <td key={m.key}>–</td>;
                return (
                  <td key={m.key}>
                    {row.answerable && <Mark ok={r.hit} />}
                    <div className="eval-muted">{r.pages.join(", ") || "none"}</div>
                  </td>
                );
              })}
              <td>{row.answer ? <Mark ok={row.answer.correct} /> : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Evaluation() {
  const [benchmark, setBenchmark] = useState(null);
  const [latest, setLatest] = useState(null);
  const [history, setHistory] = useState([]);
  const [includeAnswers, setIncludeAnswers] = useState(true);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchBenchmark(), fetchEvaluationResults()])
      .then(([bench, saved]) => {
        if (cancelled) return;
        setBenchmark(bench);
        setLatest(saved.latest);
        setHistory(saved.history || []);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof EvaluationUnavailableError) setUnavailable(true);
        setError(err.message);
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  const handleRun = async () => {
    setRunning(true);
    setError("");
    try {
      const report = await runEvaluation({ includeAnswers });
      setLatest(report);
      const saved = await fetchEvaluationResults().catch(() => null);
      if (saved) setHistory(saved.history || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const summary = latest?.summary;
  const hybrid = summary?.retrieval?.hybrid;
  const semantic = summary?.retrieval?.semantic;
  const answers = summary?.answers;
  const caseCount = benchmark?.cases?.length || 0;

  return (
    <main className="documents-page">
      <section className="documents-hero">
        <span className="documents-hero__label">Evaluation</span>
        <h1>How accurate is it?</h1>
        <p>
          Run a fixed test set through the same retrieval and answer pipeline the app uses, and compare
          semantic, keyword and hybrid search side by side.
        </p>
      </section>

      <section className="documents-panel eval-panel">
        {loading && <p className="eval-muted">Loading…</p>}
        {unavailable && <p className="eval-error">{error}</p>}

        {!loading && !unavailable && (
          <>
            <div className="eval-run">
              <div>
                <h2>{benchmark?.name || "Benchmark"}</h2>
                <p className="eval-muted">{benchmark?.description}</p>
              </div>
              <div className="eval-run__controls">
                <label className="eval-check">
                  <input
                    type="checkbox"
                    checked={includeAnswers}
                    onChange={(e) => setIncludeAnswers(e.target.checked)}
                    disabled={running}
                  />
                  Also grade answers (about a minute, {caseCount} Gemini answers)
                </label>
                <button type="button" className="eval-button" onClick={handleRun} disabled={running}>
                  {running ? "Running…" : "Run evaluation"}
                </button>
              </div>
            </div>
            {running && (
              <p className="eval-muted">
                Running {caseCount} questions{includeAnswers ? " and grading the answers" : ""}. Keep this page open.
              </p>
            )}
            {error && !unavailable && <p className="eval-error">{error}</p>}

            {!latest && !running && (
              <p className="eval-empty">No results yet. Press “Run evaluation” to measure the pipeline.</p>
            )}

            {latest && (
              <>
                <p className="eval-muted eval-meta">
                  Last run {formatDate(latest.run_at)} · top {latest.top_k} results · {latest.duration_seconds}s
                  {summary.errors > 0 && ` · ${summary.errors} question(s) failed`}
                </p>

                <div className="eval-tiles">
                  {answers && (
                    <StatTile
                      label="Answer accuracy"
                      value={pct(answers.accuracy)}
                      help="Answers with the expected facts, plus 'not found' for questions the document doesn't answer"
                    />
                  )}
                  <StatTile
                    label={`Hybrid hit rate @${latest.top_k}`}
                    value={pct(hybrid?.hit_rate)}
                    help={`Semantic alone: ${pct(semantic?.hit_rate)}`}
                  />
                  <StatTile
                    label="Hybrid MRR"
                    value={num(hybrid?.mrr)}
                    help={`Semantic alone: ${num(semantic?.mrr)}`}
                  />
                  {answers && (
                    <StatTile
                      label="Citation accuracy"
                      value={pct(answers.citation_accuracy)}
                      help="Answers that cite a passage from the right page"
                    />
                  )}
                  {answers && (
                    <StatTile
                      label="Says “not found” correctly"
                      value={pct(answers.refusal_accuracy)}
                      help="Questions the document does not answer"
                    />
                  )}
                  {answers && (
                    <StatTile label="Avg answer time" value={`${answers.avg_seconds ?? "–"}s`} />
                  )}
                </div>

                <h3 className="eval-heading">Retrieval: semantic vs keyword vs hybrid</h3>
                <RetrievalChart retrieval={summary.retrieval} topK={latest.top_k} />

                <h3 className="eval-heading">Question by question</h3>
                <CaseTable results={latest.results || []} />
              </>
            )}

            {history.length > 1 && (
              <>
                <h3 className="eval-heading">Earlier runs</h3>
                <div className="eval-table-wrap">
                  <table className="eval-table eval-table--compact">
                    <thead>
                      <tr>
                        <th scope="col">When</th>
                        <th scope="col">Answer accuracy</th>
                        <th scope="col">Hybrid hit rate</th>
                        <th scope="col">Hybrid MRR</th>
                        <th scope="col">Semantic MRR</th>
                        <th scope="col">Duration</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((run, i) => (
                        <tr key={`${run.run_at}-${i}`}>
                          <td>{formatDate(run.run_at)}</td>
                          <td>{pct(run.summary?.answers?.accuracy)}</td>
                          <td>{pct(run.summary?.retrieval?.hybrid?.hit_rate)}</td>
                          <td>{num(run.summary?.retrieval?.hybrid?.mrr)}</td>
                          <td>{num(run.summary?.retrieval?.semantic?.mrr)}</td>
                          <td>{run.duration_seconds}s</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </section>
    </main>
  );
}

export default Evaluation;
