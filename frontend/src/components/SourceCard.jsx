import { useEffect, useRef } from "react";
import { highlightPassage } from "../lib/citations";

// One source passage. When "active" (its citation was clicked), the card is
// outlined, scrolled into view, and the sentence that best matches the
// cited answer sentence is highlighted.
function SourceCard({ source, number, active = false, sentence = "" }) {
  const ref = useRef(null);
  const title = source?.document || source?.document_name || "Source document";
  const pageNumber = source?.page_number ? `Page ${source.page_number}` : "Source evidence";
  const text = source?.text || source?.content || "Relevant document evidence will appear here.";
  const parts = active ? highlightPassage(text, sentence) : [{ text, highlight: false }];

  useEffect(() => {
    if (active && ref.current) {
      ref.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [active, sentence]);

  return (
    <li ref={ref} className={`source-card${active ? " source-card--active" : ""}`}>
      <div className="source-card__header">
        <span className="source-card__badge">{number ? `Source ${number}` : "Evidence"}</span>
        <span className="source-card__meta">{pageNumber}</span>
      </div>

      <h4>{title}</h4>
      <p className="source-card__text">
        {parts.map((part, index) => (part.highlight ? <mark key={index}>{part.text}</mark> : part.text))}
      </p>
    </li>
  );
}

export default SourceCard;
