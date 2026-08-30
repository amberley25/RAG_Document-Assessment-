function SourceCard({ source }) {
  const title = source?.document_name || "Source document";
  const pageNumber = source?.page_number ? `Page ${source.page_number}` : "Source evidence";

  return (
    <li className="source-card">
      <div className="source-card__header">
        <span className="source-card__badge">Evidence</span>
        <span className="source-card__meta">{pageNumber}</span>
      </div>

      <h4>{title}</h4>
      <p>{source?.text || source?.content || "Relevant document evidence will appear here."}</p>
    </li>
  );
}

export default SourceCard;
