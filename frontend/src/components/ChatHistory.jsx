import "./ChatHistory.css";

function formatWhen(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const sameDay = date.toDateString() === new Date().toDateString();
  return sameDay
    ? date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
    : date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

// The user's earlier questions. Picking one shows its answer and sources again
// without asking the backend a second time.
function ChatHistory({ entries, activeId, onOpen, onRemove, onClear }) {
  if (entries.length === 0) {
    return null;
  }

  return (
    <section className="chat-history" aria-labelledby="chat-history-title">
      <div className="chat-history__header">
        <h3 id="chat-history-title">
          Chat history <span className="chat-history__count">{entries.length}</span>
        </h3>
        <button
          type="button"
          className="chat-history__clear"
          onClick={() => {
            if (window.confirm("Clear all saved questions and answers in this browser?")) onClear();
          }}
        >
          Clear all
        </button>
      </div>
      <p className="chat-history__note">Saved in this browser only. Select a question to see its answer again.</p>

      <ul className="chat-history__list">
        {entries.map((entry) => (
          <li key={entry.id} className={`chat-history__item ${entry.id === activeId ? "is-active" : ""}`}>
            <button type="button" className="chat-history__open" onClick={() => onOpen(entry)}>
              <span className="chat-history__question">{entry.question}</span>
              <span className="chat-history__meta">
                {formatWhen(entry.askedAt)}
                {entry.documentNames?.length > 0 && ` · ${entry.documentNames.join(", ")}`}
              </span>
            </button>
            <button
              type="button"
              className="chat-history__remove"
              onClick={() => onRemove(entry.id)}
              aria-label={`Remove "${entry.question}" from history`}
              title="Remove from history"
            >
              ×
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default ChatHistory;
