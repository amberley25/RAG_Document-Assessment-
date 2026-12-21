import { apiUrl } from "../config/api";
import { errorMessageFrom, getAuthHeaders } from "./supabase";

// Ask a question and receive the answer piece by piece.
// onText(fullTextSoFar) runs each time more of the answer arrives.
// Resolves with the same object /ask returns: { question, answer, sources, retrieved_chunks }.
export async function askQuestionStreaming(body, onText) {
  const headers = {
    "Content-Type": "application/json",
    ...(await getAuthHeaders()),
  };

  const response = await fetch(apiUrl("/ask/stream"), {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });

  // A backend without /ask/stream yet answers 404 "Not Found" or 405:
  // fall back to the normal /ask so the page keeps working during deploys.
  if (response.status === 405 || response.status === 404) {
    const data = await response.json().catch(() => ({}));
    if (response.status === 405 || data?.detail === "Not Found") {
      return askQuestionOnce(body, headers, onText);
    }
    throw new Error(errorMessageFrom(data, "The backend could not answer the question."));
  }

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(errorMessageFrom(data, "The backend could not answer the question."));
  }

  if (!response.body) {
    // Very old browsers: no streaming reader, read it all at once.
    return handleEvents((await response.text()).split("\n"), onText, { text: "" });
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const state = { text: "" };
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    const result = handleEvents(lines, onText, state);
    if (result) return result;
  }

  const result = handleEvents([buffer + decoder.decode()], onText, state);
  if (result) return result;
  throw new Error("The answer stopped before it finished. Please try again.");
}

// Returns the final result on a "done" event, throws on an "error" event,
// otherwise returns null after passing new text to onText.
function handleEvents(lines, onText, state) {
  for (const line of lines) {
    if (!line.trim()) continue;
    const event = JSON.parse(line);
    if (event.type === "token") {
      state.text += event.text || "";
      onText(state.text);
    } else if (event.type === "error") {
      throw new Error(event.message || "The backend could not answer the question.");
    } else if (event.type === "done") {
      const { type: _type, ...result } = event;
      onText(result.answer || state.text);
      return result;
    }
  }
  return null;
}

async function askQuestionOnce(body, headers, onText) {
  const response = await fetch(apiUrl("/ask"), {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(errorMessageFrom(data, "The backend could not answer the question."));
  }
  onText(typeof data?.answer === "string" ? data.answer : "");
  return data;
}
