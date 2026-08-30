function AskAI() {
  return (
    <main className="page-container">
      <div className="page-header">
        <p className="tag">RAG QUESTION ANSWERING</p>
        <h1>Ask Your Document</h1>

        <p>
          Ask questions and receive answers generated from the information
          available in your document.
        </p>
      </div>

      <div className="workspace-card">
        <div className="chat-placeholder">
          <div className="feature-icon">💬</div>

          <h2>Ask a Question</h2>

          <p>
            RAG pipeline connection will be added during the backend integration
            milestone.
          </p>
        </div>

        <div className="question-box">
          <input
            type="text"
            placeholder="Ask something about your document..."
          />

          <button>Ask AI</button>
        </div>
      </div>
    </main>
  );
}

export default AskAI;