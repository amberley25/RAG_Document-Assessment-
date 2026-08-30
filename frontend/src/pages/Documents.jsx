import { useState } from "react";
import QuestionForm from "../components/QuestionForm";
import AnswerCard from "../components/AnswerCard";
import SourceCard from "../components/SourceCard";
import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import FileUpload from "../components/FileUpload";
import DocumentStatus from "../components/DocumentStatus";
import "./Documents.css";

const sampleResponse = {
  question: "What are the main responsibilities described in the document?",
  answer:
    "The document outlines the primary responsibilities of the role as overseeing document processing, coordinating retrieval workflows, and ensuring that responses are grounded in the most relevant evidence from the indexed content.",
  sources: [
    {
      document_name: "project_overview.pdf",
      page_number: 3,
      text:
        "The system is responsible for processing uploaded documents, retrieving semantically relevant passages, and producing evidence-backed answers from the source material.",
    },
    {
      document_name: "project_overview.pdf",
      page_number: 7,
      text:
        "Key responsibilities include semantic search, document chunking, and response generation grounded in retrieved evidence and source references.",
    },
  ],
  retrieved_chunks: [
    "Chunk 1: document processing and semantic retrieval workflow",
    "Chunk 2: evidence-backed answer generation",
  ],
  document_name: "project_overview.pdf",
  page_number: 3,
};

function Documents() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileError, setFileError] = useState("");
  const [uploadStatus, setUploadStatus] = useState("idle");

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

  const handleProcessDocument = () => {
    if (!selectedFile) {
      return;
    }

    setUploadStatus("processing");
    setFileError("");

    window.setTimeout(() => {
      setUploadStatus("complete");
    }, 900);
  };

  const handleSubmit = (event) => {
    event.preventDefault();

    if (!question.trim()) {
      return;
    }

    if (uploadStatus !== "complete") {
      setFileError("Please process a document before asking questions.");
      return;
    }

    setLoading(true);

    window.setTimeout(() => {
      const nextResponse = {
        ...sampleResponse,
        question: question.trim(),
      };

      setResponse(nextResponse);
      setLoading(false);
    }, 900);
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

          <DocumentStatus file={selectedFile} uploadStatus={uploadStatus} />
        </div>

        {uploadStatus !== "complete" && (
          <div className="upload-block__waiting">
            <p>Document assessment is waiting for a processed document.</p>
          </div>
        )}

        <QuestionForm question={question} setQuestion={setQuestion} onSubmit={handleSubmit} loading={loading} />

        {loading && <LoadingState />}

        {!loading && !response && <EmptyState />}

        {!loading && response && (
          <>
            <div className="answer-section">
              <h3>Answer</h3>
              <AnswerCard data={response} />
            </div>

            {response.retrieved_chunks && response.retrieved_chunks.length > 0 && (
              <div className="answer-section">
                <h3>Retrieved Chunks</h3>
                <ul className="sources-list">
                  {response.retrieved_chunks.map((chunk, index) => (
                    <li key={`${chunk}-${index}`} className="source-card">
                      <div className="source-card__header">
                        <span className="source-card__badge">Chunk</span>
                        <span className="source-card__meta">#{index + 1}</span>
                      </div>
                      <p>{chunk}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="sources-section">
              <h3>Source Evidence</h3>
              <ul className="sources-list">
                {response.sources?.map((source, index) => (
                  <SourceCard key={`${source.document_name}-${source.page_number}-${index}`} source={source} />
                ))}
              </ul>
            </div>
          </>
        )}
      </section>
    </main>
  );
}

export default Documents;