function LoadingState() {
  return (
    <div className="loading-state" aria-live="polite">
      <div className="loading-state__spinner" aria-hidden="true" />
      <p>Searching the document and preparing a grounded answer...</p>
    </div>
  );
}

export default LoadingState;
