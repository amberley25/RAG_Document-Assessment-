import { useCallback, useEffect, useState } from "react";
import { deleteDocument, fetchDocuments, LibraryUnavailableError } from "../lib/library";

// Which documents Ask and Assessment search. Kept in this browser so the
// choice made on one page carries over to the other.
const STORAGE_KEY = "rag.selectedDocumentIds";

function readStoredSelection() {
  try {
    const value = JSON.parse(window.localStorage.getItem(STORAGE_KEY));
    return Array.isArray(value) ? value : null;
  } catch {
    return null;
  }
}

function storeSelection(ids) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Private mode or storage full: the choice just won't be remembered.
  }
}

// Loads the user's library and tracks which documents are chosen.
// With nothing remembered yet, every document is chosen.
export default function useLibrary() {
  const [documents, setDocuments] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [unavailable, setUnavailable] = useState(false);

  const applyDocuments = useCallback((list, extraSelected = []) => {
    setDocuments(list);
    const ids = list.map((doc) => doc.id);
    const stored = readStoredSelection();
    const base = stored === null ? ids : stored.filter((id) => ids.includes(id));
    const next = [...new Set([...base, ...extraSelected.filter((id) => ids.includes(id))])];
    setSelectedIds(next);
    storeSelection(next);
  }, []);

  const refresh = useCallback(
    async (extraSelected = []) => {
      setLoading(true);
      setError("");
      try {
        applyDocuments(await fetchDocuments(), extraSelected);
        setUnavailable(false);
      } catch (err) {
        if (err instanceof LibraryUnavailableError) {
          setUnavailable(true);
        } else {
          setError(err.message || "Could not load your documents.");
        }
      } finally {
        setLoading(false);
      }
    },
    [applyDocuments],
  );

  useEffect(() => {
    refresh();
  }, [refresh]);

  const toggle = (id) => {
    setSelectedIds((current) => {
      const next = current.includes(id) ? current.filter((value) => value !== id) : [...current, id];
      storeSelection(next);
      return next;
    });
  };

  const selectAll = (all) => {
    const next = all ? documents.map((doc) => doc.id) : [];
    storeSelection(next);
    setSelectedIds(next);
  };

  const remove = async (id) => {
    setError("");
    try {
      const remaining = await deleteDocument(id);
      if (remaining) {
        applyDocuments(remaining);
      } else {
        await refresh();
      }
    } catch (err) {
      setError(err.message || "Could not delete the document.");
    }
  };

  return { documents, selectedIds, loading, error, unavailable, refresh, toggle, selectAll, remove };
}
