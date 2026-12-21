// Past questions and answers, kept in this browser's localStorage.
// Supabase is used for sign-in only, so history is not stored on any server.
// Each signed-in user gets their own list on a shared computer.
const MAX_ENTRIES = 30;

function storageKey(userId) {
  return `rag.chatHistory.${userId || "guest"}`;
}

export function loadHistory(userId) {
  try {
    const value = JSON.parse(window.localStorage.getItem(storageKey(userId)));
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

function saveHistory(userId, entries) {
  // If storage is full, drop the oldest answers until the list fits.
  let list = entries.slice(0, MAX_ENTRIES);
  while (list.length > 0) {
    try {
      window.localStorage.setItem(storageKey(userId), JSON.stringify(list));
      return list;
    } catch {
      list = list.slice(0, -1);
    }
  }
  try {
    window.localStorage.removeItem(storageKey(userId));
  } catch {
    // Storage blocked entirely: history lasts for this visit only.
  }
  return entries.slice(0, MAX_ENTRIES);
}

// Adds a finished answer to the top of the list and returns the new list.
// retrieved_chunks is left out: it repeats the sources and fills storage fast.
export function addToHistory(userId, entries, { question, response, documentNames }) {
  const { retrieved_chunks: _chunks, ...kept } = response || {};
  const entry = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    askedAt: new Date().toISOString(),
    question,
    documentNames: documentNames || [],
    response: kept,
  };
  return saveHistory(userId, [entry, ...entries]);
}

export function removeFromHistory(userId, entries, id) {
  return saveHistory(userId, entries.filter((entry) => entry.id !== id));
}

export function clearHistory(userId) {
  try {
    window.localStorage.removeItem(storageKey(userId));
  } catch {
    // Nothing to clear.
  }
  return [];
}
