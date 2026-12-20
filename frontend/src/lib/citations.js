// Helpers for the [n] citation markers the backend asks Gemini to write.
// A marker's number matches source.citation in the /ask, /ask/stream and
// /assess responses.

const CITATION_PATTERN = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

// The citation number of a source. Older backends sent no "citation" field;
// their sources were already in SOURCE order, so fall back to the position.
export function citationNumber(source, index) {
  const value = Number(source?.citation);
  return Number.isInteger(value) && value > 0 ? value : index + 1;
}

// Split an answer into text pieces and citation pieces:
// [{ type: "text", text }, { type: "cite", numbers: [1, 3], sentence }]
// "sentence" is the answer sentence the citation belongs to, used to find
// the matching words in the cited passage.
export function splitAnswer(answer) {
  const text = typeof answer === "string" ? answer : "";
  const pieces = [];
  let last = 0;

  for (const match of text.matchAll(CITATION_PATTERN)) {
    if (match.index > last) {
      pieces.push({ type: "text", text: text.slice(last, match.index) });
    }
    pieces.push({
      type: "cite",
      raw: match[0],
      numbers: match[1].split(",").map((n) => Number(n.trim())),
      sentence: sentenceBefore(text.slice(0, match.index)),
    });
    last = match.index + match[0].length;
  }

  if (last < text.length) {
    pieces.push({ type: "text", text: text.slice(last) });
  }
  return pieces;
}

// The last sentence of the text before a marker, without other markers.
function sentenceBefore(text) {
  const clean = text.replace(CITATION_PATTERN, "").trim();
  const sentences = clean.split(/[.!?]\s+/).filter((s) => s.trim());
  return (sentences[sentences.length - 1] || "").trim();
}

const STOP_WORDS = new Set([
  "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "was", "were", "be", "by",
  "with", "as", "at", "it", "this", "that", "from", "which", "can", "will", "has", "have", "not",
]);

function words(text) {
  return (text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => w.length > 1 && !STOP_WORDS.has(w));
}

// Split a passage into the parts to show, marking the sentence that shares
// the most words with the cited answer sentence: [{ text, highlight }].
// With no answer sentence, or no overlap, nothing is marked.
export function highlightPassage(passage, answerSentence) {
  const text = typeof passage === "string" ? passage : "";
  const wanted = new Set(words(answerSentence || ""));
  if (!text || wanted.size === 0) {
    return [{ text, highlight: false }];
  }

  const sentences = text.match(/[^.!?\n]*(?:[.!?]+|\n+)|[^.!?\n]+$/g) || [text];
  let best = -1;
  let bestScore = 0;
  sentences.forEach((sentence, index) => {
    const score = words(sentence).filter((w) => wanted.has(w)).length;
    if (score > bestScore) {
      best = index;
      bestScore = score;
    }
  });

  if (best < 0) {
    return [{ text, highlight: false }];
  }

  const parts = [];
  // Keep the space before the sentence outside the highlight.
  const lead = sentences[best].match(/^\s*/)[0];
  const before = sentences.slice(0, best).join("") + lead;
  const after = sentences.slice(best + 1).join("");
  if (before) parts.push({ text: before, highlight: false });
  parts.push({ text: sentences[best].slice(lead.length), highlight: true });
  if (after) parts.push({ text: after, highlight: false });
  return parts;
}
