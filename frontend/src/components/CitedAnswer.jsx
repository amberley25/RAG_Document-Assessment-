import { citationNumber, splitAnswer } from "../lib/citations";

// Answer text with its [n] markers turned into clickable page chips, plus a
// row of every source page under it. onCite({ number, sentence }) runs when a
// chip is clicked; activeNumber marks the chip whose passage is open.
// "Quarterly report 2026.pdf" -> "Quarterly report…" for a compact chip.
function shortName(name) {
  const base = String(name).replace(/\.pdf$/i, "");
  return base.length > 18 ? `${base.slice(0, 17)}…` : base;
}

function CitedAnswer({ answer, sources, onCite, activeNumber, className = "answer-card__text" }) {
  const list = Array.isArray(sources) ? sources : [];
  const byNumber = new Map(list.map((source, index) => [citationNumber(source, index), source]));
  const pieces = splitAnswer(answer);
  // When sources come from more than one document, chips name the document too.
  const manyDocuments = new Set(list.map((source) => source?.document)).size > 1;

  const chip = (number, sentence, key) => {
    const source = byNumber.get(number);
    if (!source) {
      // While the answer is still arriving, sources are not known yet:
      // show the marker as plain text. Afterwards, drop numbers that match no source.
      return list.length === 0 ? (
        <span key={key} className="citation-chip citation-chip--pending">
          [{number}]
        </span>
      ) : null;
    }
    const page = source.page_number;
    const document = source.document || "the document";
    const pageLabel = page != null ? `p. ${page}` : `[${number}]`;
    return (
      <button
        key={key}
        type="button"
        className={`citation-chip${activeNumber === number ? " citation-chip--active" : ""}`}
        onClick={() => onCite?.({ number, sentence })}
        title={`Show the passage from ${document}, page ${page ?? "?"}`}
      >
        {manyDocuments ? `${shortName(document)} ${pageLabel}` : pageLabel}
      </button>
    );
  };

  return (
    <>
      <p className={className}>
        {pieces.map((piece, index) =>
          piece.type === "text"
            ? piece.text
            : piece.numbers.map((number, n) => chip(number, piece.sentence, `${index}-${n}`)),
        )}
      </p>

      {list.length > 0 && (
        <div className="citation-row">
          <span className="citation-row__label">Sources:</span>
          {list.map((source, index) => chip(citationNumber(source, index), "", `row-${index}`))}
        </div>
      )}
    </>
  );
}

export default CitedAnswer;
