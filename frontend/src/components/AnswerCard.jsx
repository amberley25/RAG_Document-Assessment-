import CitedAnswer from "./CitedAnswer";

function AnswerCard({ data, answer, onCite, activeNumber }) {
  if (!data && !answer) {
    return null;
  }

  const answerText = typeof answer === "string" ? answer : data?.answer || "";
  const sources = Array.isArray(data?.sources) ? data.sources : [];
  const documents = [...new Set(sources.map((source) => source?.document).filter(Boolean))];
  const label =
    documents.length > 1 ? `${documents.length} documents` : documents[0] || "Document";

  return (
    <article className="answer-card">
      <div className="answer-card__header">
        <span className="eyebrow">Answer</span>
        <span className="answer-card__meta">{label}</span>
      </div>

      <CitedAnswer answer={answerText} sources={sources} onCite={onCite} activeNumber={activeNumber} />
    </article>
  );
}

export default AnswerCard;
