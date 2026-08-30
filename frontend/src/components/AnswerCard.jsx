function AnswerCard({ data, answer }) {
  if (!data && !answer) {
    return null;
  }

  const answerText = typeof answer === "string" ? answer : data?.answer || "";

  return (
    <article className="answer-card">
      <div className="answer-card__header">
        <span className="eyebrow">Answer</span>
        <span className="answer-card__meta">
          {data?.document_name || "Document"}
          {data?.page_number ? ` • Page ${data.page_number}` : ""}
        </span>
      </div>

      <p className="answer-card__text">{answerText}</p>
    </article>
  );
}

export default AnswerCard;
