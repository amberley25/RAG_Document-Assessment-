// Evaluation dashboard API: run the test set and read saved results.
import { apiUrl } from "../config/api";
import { errorMessageFrom, getAuthHeaders } from "./supabase";

export class EvaluationUnavailableError extends Error {}

async function readJson(response, fallback) {
  const data = await response.json().catch(() => ({}));
  if (response.status === 404 && data?.detail === "Not Found") {
    throw new EvaluationUnavailableError("This backend does not have the evaluation feature yet.");
  }
  if (!response.ok) {
    throw new Error(errorMessageFrom(data, fallback));
  }
  return data;
}

export async function fetchEvaluationResults() {
  const response = await fetch(apiUrl("/eval/results"), { headers: await getAuthHeaders() });
  return readJson(response, "Could not load evaluation results.");
}

export async function fetchBenchmark() {
  const response = await fetch(apiUrl("/eval/benchmark"));
  return readJson(response, "Could not load the test set.");
}

export async function runEvaluation({ includeAnswers = true, topK = 5 } = {}) {
  const response = await fetch(apiUrl("/eval/run"), {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(await getAuthHeaders()) },
    body: JSON.stringify({ test_set: "benchmark", include_answers: includeAnswers, top_k: topK }),
  });
  return readJson(response, "The evaluation could not be run.");
}
