import { Link } from "react-router-dom";

function EmptyState() {
  return (
    <div className="empty-state">
      <div className="empty-state__icon">📄</div>
      <h3>No question submitted yet</h3>
      <p>
        Ask a question about the indexed document to retrieve grounded answers and supporting evidence.
      </p>
      <Link to="/" className="secondary-button">
        Return Home
      </Link>
    </div>
  );
}

export default EmptyState;
