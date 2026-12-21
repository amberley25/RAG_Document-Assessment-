import { apiUrl } from "../config/api";
import { errorMessageFrom, getAuthHeaders } from "./supabase";

// Upload a PDF to /upload and report progress.
// fetch() cannot report upload progress, so this uses XMLHttpRequest.
// onProgress({ phase, percent }) runs with:
//   phase "uploading"  - bytes are being sent; percent is 0-100
//   phase "processing" - the file arrived; the backend is reading, OCR-ing and
//                        indexing it (no percentage is available for this part)
// Resolves with the same JSON /upload returns, or throws an Error with the
// backend's message.
export async function uploadWithProgress(file, onProgress = () => {}) {
  const headers = await getAuthHeaders();

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", apiUrl("/upload"));
    Object.entries(headers).forEach(([name, value]) => xhr.setRequestHeader(name, value));

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable) return;
      const percent = Math.round((event.loaded / event.total) * 100);
      onProgress({ phase: percent >= 100 ? "processing" : "uploading", percent });
    };
    xhr.upload.onload = () => onProgress({ phase: "processing", percent: 100 });

    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        // Not JSON (for example a proxy error page): fall through to the generic message.
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        reject(new Error(errorMessageFrom(data, "Upload failed.")));
      }
    };
    xhr.onerror = () => reject(new Error("Unable to reach the backend. Check your connection and try again."));
    xhr.ontimeout = () => reject(new Error("The upload timed out. Please try again."));

    const formData = new FormData();
    formData.append("file", file, file.name);
    onProgress({ phase: "uploading", percent: 0 });
    xhr.send(formData);
  });
}
