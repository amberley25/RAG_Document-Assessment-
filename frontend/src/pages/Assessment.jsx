import { useState } from "react";
import { Link } from "react-router-dom";
import SourceCard from "../components/SourceCard";
import CitedAnswer from "../components/CitedAnswer";
import DocumentLibrary from "../components/DocumentLibrary";
import useLibrary from "../hooks/useLibrary";
import { citationNumber } from "../lib/citations";
import { apiUrl } from "../config/api";
import { getAuthHeaders } from "../lib/supabase";
import { downloadAssessmentReport } from "../lib/reportExport";
import "./Documents.css";
import "./Assessment.css";

const STATUS_LABELS = {
  FOUND: "Found",
  PARTIALLY_FOUND: "Partially found",
  NOT_FOUND: "Not found",
  ERROR: "Error",
};

const EXAMPLE_CRITERIA = [
  { criterion: "Purpose", question: "What is the main purpose of this document?" },
  { criterion: "Responsibilities", question: "What responsibilities or obligations does the document describe?" },
  { criterion: "Dates and deadlines", question: "What dates or deadlines are mentioned in the document?" },
];

let nextId = 0;
const newRow = (row = { criterion: "", question: "" }) => ({ ...row, id: nextId++ });

const readErrorMessage = (data, fallback) => {
  const detail = data?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (detail?.message) {
    return detail.message;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item?.msg).filter(Boolean).join(" ") || fallback;
  }
  return data?.message || fallback;
};

function Assessment() {
  const [rows, setRows] = useState(() => EXAMPLE_CRITERIA.map((row) => newRow(row)));
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [result, setResult] = useState(null);
  // Names of the documents the current result was assessed against (for the report).
  const [assessedDocuments, setAssessedDocuments] = useState([]);
  const [exporting, setExporting] = useState("");
  const [exportError, setExportError] = useState("");
  // Per result (by position): which citation was clicked, and whether its evidence list is open.
  const [activeCitations, setActiveCitations] = useState({});
  const [openEvidence, setOpenEvidence] = useState({});
  const library = useLibrary();
  const noDocumentsChosen = !library.unavailable && library.selectedIds.length === 0;

  const showCitation = (resultIndex, citation) => {
    setActiveCitations((current) => ({ ...current, [resultIndex]: citation }));
    setOpenEvidence((current) => ({ ...current, [resultIndex]: true }));
  };

  const filledRows = rows.filter((row) => row.criterion.trim() && row.question.trim());
  const hasIncompleteRow = rows.some((row) => Boolean(row.criterion.trim()) !== Boolean(row.question.trim()));

  const updateRow = (id, field, value) => {
    setRows((current) => current.map((row) => (row.id === id ? { ...row, [field]: value } : row)));
  };

  const removeRow = (id) => {
    setRows((current) => current.filter((row) => row.id !== id));
  };

  const addRow = () => {
    setRows((current) => [...current, newRow()]);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (loading) {
      return;
    }

    if (hasIncompleteRow) {
      setErrorMessage("Each criterion needs both a name and a question.");
      return;
    }

    if (filledRows.length === 0) {
      setErrorMessage("Add at least one criterion.");
      return;
    }

    if (noDocumentsChosen) {
      setErrorMessage(
        library.documents.length === 0
          ? "Upload a PDF on the Documents page first."
          : "Tick at least one document to assess.",
      );
      return;
    }

    setLoading(true);
    setErrorMessage("");
    setResult(null);
    setExportError("");
    setActiveCitations({});
    setOpenEvidence({});

    try {
      const response = await fetch(apiUrl("/assess"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(await getAuthHeaders()),
        },
        body: JSON.stringify({
          criteria: filledRows.map((row) => ({
            criterion: row.criterion.trim(),
            question: row.question.trim(),
          })),
          top_k: 5,
          ...(library.unavailable ? {} : { document_ids: library.selectedIds }),
        }),
      });

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(readErrorMessage(data, "The backend could not run the assessment."));
      }

      setResult(data);
      setAssessedDocuments(
        library.unavailable
          ? []
          : library.documents.filter((doc) => library.selectedIds.includes(doc.id)).map((doc) => doc.name),
      );
    } catch (error) {
      setErrorMessage(error.message || "Unable to connect to the backend.");
    } finally {
      setLoading(false);
    }
  };

  const results = Array.isArray(result?.assessment_results) ? result.assessment_results : [];

  const handleExport = async (format) => {
    if (exporting || !result) {
      return;
    }
    setExporting(format);
    setExportError("");
    try {
      await downloadAssessmentReport(format, result, assessedDocuments);
    } catch (error) {
      setExportError(error.message || "The report could not be downloaded.");
    } finally {
      setExporting("");
    }
  };

  return (
    <main className="documents-page">
      <header className="documents-hero">
        <span className="documents-hero__label">Document Verification</span>
        <h1>Criteria Assessment</h1>
        <p>
          Check whether your documents contain the information you need. Each criterion is answered from the
          documents you tick, with the evidence (document and page) it was based on.
        </p>
      </header>

      <section className="documents-panel">
        {library.unavailable ? (
          <div className="upload-block__waiting">
            <p>
              The assessment runs on the most recently processed document. <Link to="/documents">Upload a PDF on the
              Documents page</Link> first.
            </p>
          </div>
        ) : (
          <DocumentLibrary
            library={library}
            title="Documents to assess"
            emptyHint={
              <>
                No documents yet. <Link to="/documents">Upload a PDF on the Documents page</Link> first.
              </>
            }
          />
        )}

        <form className="assessment-form" onSubmit={handleSubmit}>
          <h2 className="assessment-form__title">Assessment criteria</h2>

          <ol className="criteria-list">
            {rows.map((row, index) => (
              <li key={row.id} className="criteria-row">
                <div className="criteria-row__fields">
                  <label className="criteria-row__label" htmlFor={`criterion-${row.id}`}>
                    Criterion {index + 1}
                  </label>
                  <input
                    id={`criterion-${row.id}`}
                    className="criteria-row__input"
                    type="text"
                    value={row.criterion}
                    onChange={(event) => updateRow(row.id, "criterion", event.target.value)}
                    placeholder="Name, for example: Contact details"
                    disabled={loading}
                  />
                  <label className="criteria-row__label" htmlFor={`question-${row.id}`}>
                    Question
                  </label>
                  <textarea
                    id={`question-${row.id}`}
                    className="question-form__textarea criteria-row__question"
                    value={row.question}
                    onChange={(event) => updateRow(row.id, "question", event.target.value)}
                    placeholder="What should the document answer for this criterion?"
                    rows={2}
                    disabled={loading}
                  />
                </div>
                <button
                  type="button"
                  className="secondary-button criteria-row__remove"
                  onClick={() => removeRow(row.id)}
                  disabled={loading || rows.length === 1}
                  aria-label={`Remove criterion ${index + 1}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>

          <div className="assessment-form__actions">
            <button type="button" className="secondary-button" onClick={addRow} disabled={loading}>
              Add criterion
            </button>
            <button
              type="submit"
              className="primary-button"
              disabled={loading || filledRows.length === 0 || noDocumentsChosen}
            >
              {loading ? "Assessing..." : `Run assessment (${filledRows.length})`}
            </button>
          </div>
        </form>

        {loading && (
          <div className="loading-state" aria-live="polite">
            <div className="loading-state__spinner" aria-hidden="true" />
            <p>Checking each criterion against the document. This can take a few minutes.</p>
          </div>
        )}

        {!loading && errorMessage && (
          <div className="answer-section">
            <div className="empty-state" role="alert">
              <div className="empty-state__icon">⚠️</div>
              <h3>Unable to run the assessment</h3>
              <p>{errorMessage}</p>
            </div>
          </div>
        )}

        {!loading && result && (
          <div className="answer-section">
            <div className="assessment-results__header">
              <h3>Results</h3>
              <div className="assessment-export">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => handleExport("pdf")}
                  disabled={Boolean(exporting) || results.length === 0}
                >
                  {exporting === "pdf" ? "Preparing PDF..." : "Download PDF"}
                </button>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => handleExport("csv")}
                  disabled={Boolean(exporting) || results.length === 0}
                >
                  {exporting === "csv" ? "Preparing CSV..." : "Download CSV"}
                </button>
              </div>
            </div>
            {exportError && (
              <p className="assessment-result__error" role="alert">
                {exportError}
              </p>
            )}

            <div className="assessment-summary">
              <div className="assessment-summary__item">
                <strong>{result.total_criteria ?? results.length}</strong>
                <span>Criteria</span>
              </div>
              <div className="assessment-summary__item status-found">
                <strong>{result.found ?? 0}</strong>
                <span>Found</span>
              </div>
              <div className="assessment-summary__item status-partially_found">
                <strong>{result.partially_found ?? 0}</strong>
                <span>Partially found</span>
              </div>
              <div className="assessment-summary__item status-not_found">
                <strong>{result.not_found ?? 0}</strong>
                <span>Not found</span>
              </div>
              {(result.errors ?? 0) > 0 && (
                <div className="assessment-summary__item status-error">
                  <strong>{result.errors}</strong>
                  <span>Errors</span>
                </div>
              )}
            </div>

            <ul className="assessment-results">
              {results.map((item, index) => {
                const statusKey = String(item?.status || "ERROR").toLowerCase();
                const sources = Array.isArray(item?.sources) ? item.sources : [];
                const active = activeCitations[index];

                return (
                  <li key={`${item?.criterion}-${index}`} className="assessment-result">
                    <div className="assessment-result__header">
                      <h4>{item?.criterion}</h4>
                      <div className="assessment-result__badges">
                        {typeof item?.confidence === "number" && (
                          <span
                            className={`confidence-badge confidence-${String(item.confidence_label || "low").toLowerCase()}`}
                            title="How strongly the cited evidence supports this answer (0-100). A guide, not a probability."
                          >
                            Confidence {item.confidence}/100
                          </span>
                        )}
                        <span className={`status-badge status-${statusKey}`}>
                          {STATUS_LABELS[item?.status] || item?.status || "Unknown"}
                        </span>
                      </div>
                    </div>
                    <p className="assessment-result__question">{item?.question}</p>

                    {item?.answer && (
                      <CitedAnswer
                        answer={item.answer}
                        sources={sources}
                        onCite={(citation) => showCitation(index, citation)}
                        activeNumber={active?.number}
                      />
                    )}
                    {item?.error && <p className="assessment-result__error">{item.error}</p>}

                    {sources.length > 0 && (
                      <details
                        className="assessment-result__sources"
                        open={Boolean(openEvidence[index])}
                        onToggle={(event) => {
                          const isOpen = event.currentTarget.open;
                          setOpenEvidence((current) =>
                            current[index] === isOpen ? current : { ...current, [index]: isOpen },
                          );
                        }}
                      >
                        <summary>Evidence ({sources.length})</summary>
                        <ul className="sources-list">
                          {sources.map((source, sourceIndex) => {
                            const number = citationNumber(source, sourceIndex);
                            return (
                              <SourceCard
                                key={`${source?.chunk_id || source?.page_number}-${sourceIndex}`}
                                source={source}
                                number={number}
                                active={active?.number === number}
                                sentence={active?.number === number ? active.sentence : ""}
                              />
                            );
                          })}
                        </ul>
                      </details>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </section>
    </main>
  );
}

export default Assessment;
