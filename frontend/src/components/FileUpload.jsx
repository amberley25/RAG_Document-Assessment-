import { useRef } from "react";
import "./FileUpload.css";

function formatFileSize(size) {
  if (size === 0) return "0 KB";

  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  const value = size / 1024 ** index;

  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}

function FileUpload({
  selectedFile,
  fileError,
  uploadStatus,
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
            >
              Remove
            </button>
          </div>

          <button
            type="button"
            className="primary-button file-upload__process"
            onClick={onProcessDocument}
            disabled={processing}
          >
            {processing ? "Processing..." : "Process Document"}
          </button>
        </div>
      )}

      {fileError && <p className="file-upload__error">{fileError}</p>}
    </div>
  );
}

export default FileUpload;
