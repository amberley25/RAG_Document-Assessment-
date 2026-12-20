import CitedAnswer from "./CitedAnswer";

function AnswerCard({ data, answer, onCite, activeNumber }) {
  if (!data && !answer) {
    return null;
  }

  const answerText = typeof answer === "string" ? answer : data?.answer || "";
  const sources = Array.isArray(data?.sources) ? data.sources : [];
  const document = sources[0]?.document;

  return (
    <article className="answer-card">
      <div className="answer-card__header">
        <span className="eyebrow">Answer</span>
        <span className="answer-card__meta">{document || "Document"}</span>
      </div>

      <CitedAnswer answer={answerText} sources={sources} onCite={onCite} activeNumber={activeNumber} />
    </article>
  );
}

export default AnswerCard;
