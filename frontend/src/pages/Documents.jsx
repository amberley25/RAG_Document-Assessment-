import { useState } from "react";
import QuestionForm from "../components/QuestionForm";
import AnswerCard from "../components/AnswerCard";
import SourceCard from "../components/SourceCard";
import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import FileUpload from "../components/FileUpload";
import DocumentStatus from "../components/DocumentStatus";
import { apiUrl } from "../config/api";
import { errorMessageFrom, getAuthHeaders } from "../lib/supabase";
import { askQuestionStreaming } from "../lib/askStream";
import { citationNumber } from "../lib/citations";
import "./Documents.css";

function Documents() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState("");
  const [response, setResponse] = useState(null);
  const [errorMessage, setErrorMessage] = useState("");
  // The citation the user clicked: { number, sentence }, or null.
  const [activeCitation, setActiveCitation] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileError, setFileError] = useState("");
  const [uploadStatus, setUploadStatus] = useState("idle");
  const [uploadMessage, setUploadMessage] = useState("");

  const validatePdfFile = (file) => {
    if (!file) {
      return false;
    }

    if (file.type !== "application/pdf") {
      setFileError("Only PDF files are allowed.");
      return false;
    }

    setFileError("");
    return true;
  };

  const handleFileSelect = (file) => {
    if (!validatePdfFile(file)) {
      return;
    }

    setSelectedFile(file);
    setUploadStatus("selected");
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setFileError("");
    setUploadStatus("idle");
  };

  const handleProcessDocument = async () => {
    if (!selectedFile) {
      return;
    }

    setUploadStatus("processing");
    setFileError("");
    setUploadMessage("");

    try {
      const formData = new FormData();
      formData.append("file", selectedFile, selectedFile.name);

      const uploadResponse = await fetch(apiUrl("/upload"), {
        method: "POST",
        headers: await getAuthHeaders(),
        body: formData,
      });

      const data = await uploadResponse.json();

      if (!uploadResponse.ok) {
        throw new Error(errorMessageFrom(data, "Upload failed."));
      }

      setUploadStatus("complete");
      setUploadMessage(data?.message || "Document processed successfully.");
      setFileError("");
    } catch (error) {
      setUploadStatus("selected");
      setFileError(error.message || "Unable to upload the document.");
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    const trimmedQuestion = question.trim();

    if (!trimmedQuestion) {
      return;
    }

    if (uploadStatus !== "complete") {
      setFileError("Please process a document before asking questions.");
      return;
    }

    if (loading) {
      return;
    }

    setLoading(true);
    setErrorMessage("");
    setAnswer("");
    setResponse(null);
    setActiveCitation(null);

    try {
      // The answer appears as Gemini writes it; sources come once it is finished.
      const data = await askQuestionStreaming({ question: trimmedQuestion, top_k: 5 }, setAnswer);
      setResponse(data);
      setAnswer(typeof data?.answer === "string" ? data.answer : "");
    } catch (error) {
      setResponse(null);
      setAnswer("");
      setErrorMessage(error.message || "Unable to connect to the backend.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="documents-page">
      <header className="documents-hero">
        <span className="documents-hero__label">Assessment Workspace</span>
        <h1>Document Assessment</h1>
        <p>
          Upload a PDF, confirm the document is ready, and then ask questions about the indexed document to review grounded answers and supporting evidence.
        </p>
      </header>

      <section className="documents-panel">
        <div className="documents-flow">
          <span>Upload PDF</span>
          <span className="documents-flow__arrow">↓</span>
          <span>Process Document</span>
          <span className="documents-flow__arrow">↓</span>
          <span>Document Ready</span>
          <span className="documents-flow__arrow">↓</span>
          <span>Ask Questions</span>
          <span className="documents-flow__arrow">↓</span>
          <span>Answer + Sources</span>
        </div>

        <div className="upload-block">
          <div className="upload-block__header">
            <h2>Upload Document</h2>
          </div>

          <FileUpload
            selectedFile={selectedFile}
            fileError={fileError}
            uploadStatus={uploadStatus}
            onFileSelect={handleFileSelect}
            onRemoveFile={handleRemoveFile}
            onProcessDocument={handleProcessDocument}
          />

          <DocumentStatus file={selectedFile} uploadStatus={uploadStatus} uploadMessage={uploadMessage} />
        </div>

        {uploadStatus !== "complete" && (
          <div className="upload-block__waiting">
            <p>Document assessment is waiting for a processed document.</p>
          </div>
        )}

        {uploadMessage && (
          <div className="upload-block__waiting">
            <p>{uploadMessage}</p>
          </div>
        )}

        <QuestionForm question={question} setQuestion={setQuestion} onSubmit={handleSubmit} loading={loading} />

        {loading && !answer && <LoadingState />}

        {!loading && errorMessage && (
          <div className="answer-section">
            <div className="empty-state">
              <div className="empty-state__icon">⚠️</div>
              <h3>Unable to get an answer</h3>
              <p>{errorMessage}</p>
            </div>
          </div>
        )}

        {!loading && !answer && !errorMessage && <EmptyState />}

        {answer && (
          <div className="answer-section">
            <h3>Answer</h3>
            <AnswerCard
              data={response}
              answer={answer}
              onCite={setActiveCitation}
              activeNumber={activeCitation?.number}
            />
            {loading && <p className="answer-section__streaming">Still writing…</p>}
          </div>
        )}

        {!loading && answer && response && (
          <>
            {response.retrieved_chunks && response.retrieved_chunks.length > 0 && (
              <div className="answer-section">
                <h3>Retrieved Chunks</h3>
                <ul className="sources-list">
                  {response.retrieved_chunks.map((chunk, index) => (
                    <li key={`${chunk?.chunk_id || chunk?.document || index}-${index}`} className="source-card">
                      <div className="source-card__header">
                        <span className="source-card__badge">Chunk</span>
                        <span className="source-card__meta">#{index + 1}</span>
                      </div>
                      <p>{chunk?.text || chunk?.content || JSON.stringify(chunk)}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="sources-section">
              <h3>Source Evidence</h3>
              <ul className="sources-list">
                {response.sources?.map((source, index) => {
                  const number = citationNumber(source, index);
                  return (
                    <SourceCard
                      key={`${source.chunk_id || source.page_number}-${index}`}
                      source={source}
                      number={number}
                      active={activeCitation?.number === number}
                      sentence={activeCitation?.number === number ? activeCitation.sentence : ""}
                    />
                  );
                })}
              </ul>
            </div>
          </>
        )}
      </section>
    </main>
  );
}

export default Documents;