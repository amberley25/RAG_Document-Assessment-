// Backend base URL. Set VITE_API_BASE_URL at build time (for example in the
// Render static site's Environment settings) to point at another backend.
const DEFAULT_API_BASE_URL = "https://rag-document-assessment.onrender.com";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, "");

// Join the base URL and an endpoint path with exactly one slash between them.
export const apiUrl = (path) => `${API_BASE_URL}/${String(path).replace(/^\/+/, "")}`;
