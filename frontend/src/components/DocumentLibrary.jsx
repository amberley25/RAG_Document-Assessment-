import { useState } from "react";
import "./DocumentLibrary.css";

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

// The user's PDFs, each with a checkbox choosing whether questions search it.
// Pass onDelete to show a Delete button on each document.
function DocumentLibrary({ library, onDelete, title = "Your documents", emptyHint }) {
  const { documents, selectedIds, loading, error, toggle, selectAll } = library;
  const [deletingId, setDeletingId] = useState(null);
  const allChosen = documents.length > 0 && selectedIds.length === documents.length;

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.name}" from your library? This cannot be undone.`)) {
      return;
    }
    setDeletingId(doc.id);
    try {
      await onDelete(doc.id);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="document-library">
      <div className="document-library__header">
        <h2>{title}</h2>
        {documents.length > 1 && (
          <button type="button" className="document-library__all" onClick={() => selectAll(!allChosen)}>
            {allChosen ? "Clear selection" : "Select all"}
          </button>
        )}
      </div>

      {loading && documents.length === 0 && <p className="document-library__note">Loading your documents…</p>}
      {error && <p className="document-library__error" role="alert">{error}</p>}

      {!loading && documents.length === 0 && !error && (
        <p className="document-library__note">{emptyHint || "No documents yet. Upload a PDF to start."}</p>
      )}

      {documents.length > 0 && (
        <>
          <p className="document-library__note">
            Questions search the ticked documents ({selectedIds.length} of {documents.length}).
          </p>
          <ul className="document-library__list">
            {documents.map((doc) => {
              const details = [
                doc.pages ? `${doc.pages} page${doc.pages === 1 ? "" : "s"}` : "",
                doc.ocr_pages ? `${doc.ocr_pages} scanned (OCR)` : "",
                formatDate(doc.uploaded_at),
              ].filter(Boolean);
              return (
                <li key={doc.id} className="document-library__item">
                  <label className="document-library__label">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(doc.id)}
                      onChange={() => toggle(doc.id)}
                    />
                    <span className="document-library__name">{doc.name}</span>
                    {details.length > 0 && <span className="document-library__meta">{details.join(" · ")}</span>}
                  </label>
                  {onDelete && (
                    <button
                      type="button"
                      className="document-library__delete"
                      onClick={() => handleDelete(doc)}
                      disabled={deletingId === doc.id}
                    >
                      {deletingId === doc.id ? "Deleting…" : "Delete"}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

export default DocumentLibrary;
