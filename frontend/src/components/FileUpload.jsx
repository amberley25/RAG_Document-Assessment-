import { useRef } from "react";
import "./FileUpload.css";

function formatFileSize(size) {
  if (size === 0) return "0 KB";

  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  const value = size / 1024 ** index;

  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}

// Bar for the two upload stages: sending the bytes (real percentage), then
// the backend reading and indexing the PDF (no percentage, so it animates).
function UploadProgress({ progress }) {
  const sending = progress.phase === "uploading";
  const label = sending
    ? `Uploading… ${progress.percent}%`
    : "Reading and indexing the PDF… large or scanned files can take a minute.";

  return (
    <div className="file-upload__progress" role="status" aria-live="polite">
      <div
        className={`file-upload__progress-track ${sending ? "" : "file-upload__progress-track--busy"}`}
        role="progressbar"
        aria-label="Upload progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={sending ? progress.percent : undefined}
      >
        <div
          className="file-upload__progress-fill"
          style={{ width: sending ? `${progress.percent}%` : undefined }}
        />
      </div>
      <div className="file-upload__progress-steps">
        <span className={sending ? "is-active" : "is-done"}>1. Upload</span>
        <span className={sending ? "" : "is-active"}>2. Extract text &amp; OCR</span>
        <span className={sending ? "" : "is-active"}>3. Embed &amp; index</span>
      </div>
      <p className="file-upload__progress-label">{label}</p>
    </div>
  );
}

function FileUpload({
  selectedFile,
  fileError,
  uploadStatus,
  uploadProgress,
  onFileSelect,
  onRemoveFile,
  onProcessDocument,
}) {
  const inputRef = useRef(null);

  const handleInputChange = (event) => {
    const file = event.target.files?.[0];
    if (file) {
      onFileSelect(file);
    }
    event.target.value = "";
  };

  const handleDrop = (event) => {
    event.preventDefault();
    const file = event.dataTransfer.files?.[0];
    if (file) {
      onFileSelect(file);
    }
  };

  const processing = uploadStatus === "processing";

  return (
    <div className="file-upload">
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf"
        className="file-upload__input"
        onChange={handleInputChange}
      />

      {!selectedFile ? (
        <div
          className="file-upload__dropzone"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => event.preventDefault()}
          onDragEnter={(event) => event.preventDefault()}
          onDrop={handleDrop}
          role="button"
          tabIndex={0}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              inputRef.current?.click();
            }
          }}
        >
          <div className="file-upload__icon" aria-hidden="true">
            📄
          </div>
          <p className="file-upload__title">Drag and drop your PDF here</p>
          <p className="file-upload__hint">or</p>
          <button type="button" className="primary-button file-upload__button">
            Choose PDF
          </button>
          <p className="file-upload__meta">PDF files only</p>
        </div>
      ) : (
        <div className="file-upload__selected">
          <div className="file-upload__file-row">
            <div className="file-upload__file-icon" aria-hidden="true">
              📄
            </div>

            <div className="file-upload__file-info">
              <p className="file-upload__file-name">{selectedFile.name}</p>
              <p className="file-upload__file-size">{formatFileSize(selectedFile.size)}</p>
            </div>

            <button
              type="button"
              className="file-upload__remove"
              onClick={onRemoveFile}
              disabled={processing}
            >
              Remove
            </button>
          </div>

          {processing && uploadProgress ? (
            <UploadProgress progress={uploadProgress} />
          ) : (
            <button
              type="button"
              className="primary-button file-upload__process"
              onClick={onProcessDocument}
              disabled={processing}
            >
              {processing ? "Processing..." : "Process Document"}
            </button>
          )}
        </div>
      )}

      {fileError && <p className="file-upload__error">{fileError}</p>}
    </div>
  );
}

export default FileUpload;
