import "./DocumentStatus.css";

function DocumentStatus({ file, uploadStatus, uploadMessage }) {
  if (!file || uploadStatus !== "complete") {
    return null;
  }

  return (
    <div className="document-status">
      <div className="document-status__header">
        <div className="document-status__icon" aria-hidden="true">
          ✓
        </div>
        <div>
          <p className="document-status__label">Document Ready</p>
          <h3>{file.name}</h3>
        </div>
      </div>

      <div className="document-status__meta">
        <div>
          <span className="document-status__key">Status</span>
          <strong>Ready</strong>
        </div>
        <div>
          <span className="document-status__key">File Size</span>
          <strong>{file.size ? `${(file.size / 1024).toFixed(1)} KB` : "Unknown"}</strong>
        </div>
      </div>

      <p className="document-status__message">{uploadMessage || "Document is ready for assessment."}</p>
    </div>
  );
}

export default DocumentStatus;
