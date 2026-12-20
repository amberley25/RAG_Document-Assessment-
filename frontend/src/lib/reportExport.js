// Download an assessment result as a PDF or CSV report.
// The backend builds the file from the result already on screen
// (POST /assess/export), so the assessment is not run again.
import { apiUrl } from "../config/api";
import { getAuthHeaders, errorMessageFrom } from "./supabase";

export async function downloadAssessmentReport(format, report, documents = []) {
  const response = await fetch(apiUrl("/assess/export"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(await getAuthHeaders()),
    },
    body: JSON.stringify({ format, report, documents }),
  });

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(
      response.status === 404
        ? "Report export is not available on this backend yet."
        : errorMessageFrom(data, "The report could not be created."),
    );
  }

  const blob = await response.blob();
  const stamp = new Date().toISOString().slice(0, 16).replace(/[-:]/g, "").replace("T", "-");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `assessment-report-${stamp}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
