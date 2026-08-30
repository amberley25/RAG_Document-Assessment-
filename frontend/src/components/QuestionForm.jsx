function QuestionForm({ question, setQuestion, onSubmit, loading }) {
  return (
    <form className="question-form" onSubmit={onSubmit}>
      <label htmlFor="question" className="question-form__label">
        Ask a question about the indexed document
      </label>

      <textarea
        id="question"
        name="question"
        className="question-form__textarea"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        placeholder="Example: What are the main responsibilities described in the document?"
        rows={5}
        disabled={loading}
      />

      <div className="question-form__actions">
        <button type="submit" className="primary-button" disabled={loading || !question.trim()}>
          {loading ? "Asking..." : "Ask Question"}
        </button>
      </div>
    </form>
  );
}

export default QuestionForm;
