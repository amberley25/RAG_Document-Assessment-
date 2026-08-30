function AnswerCard({ data }) {
  if (!data) {
    return null;
  }

  return (
    <article className="answer-card">
      <div className="answer-card__header">
        <span className="eyebrow">Answer</span>
        <span className="answer-card__meta">
          {data.document_name || "Document"}
          {data.page_number ? ` • Page ${data.page_number}` : ""}
        </span>
      </div>

      <p className="answer-card__text">{data.answer}</p>
    </article>
  );
}

export default AnswerCard;
