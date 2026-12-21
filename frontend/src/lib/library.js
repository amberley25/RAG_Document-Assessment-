import { apiUrl } from "../config/api";
import { errorMessageFrom, getAuthHeaders } from "./supabase";

// The signed-in user's PDF library on the backend.

// Thrown when the backend is an older version without /documents, so pages
// can keep working the old way (one document, searched automatically).
export class LibraryUnavailableError extends Error {}

export async function fetchDocuments() {
  const response = await fetch(apiUrl("/documents"), { headers: await getAuthHeaders() });
  const data = await response.json().catch(() => ({}));
  if (response.status === 404 && data?.detail === "Not Found") {
    throw new LibraryUnavailableError("This backend has no document library yet.");
  }
  if (!response.ok) {
    throw new Error(errorMessageFrom(data, "Could not load your documents."));
  }
  return Array.isArray(data?.documents) ? data.documents : [];
}

export async function deleteDocument(documentId) {
  const response = await fetch(apiUrl(`/documents/${encodeURIComponent(documentId)}`), {
    method: "DELETE",
    headers: await getAuthHeaders(),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(errorMessageFrom(data, "Could not delete the document."));
  }
  return Array.isArray(data?.documents) ? data.documents : null;
}
