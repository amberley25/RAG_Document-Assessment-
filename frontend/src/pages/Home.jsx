import { Link } from "react-router-dom";
import "./Home.css";

const workflowSteps = [
  {
    number: "01",
    title: "Upload Document",
    description: "Add a PDF or indexed resource to the document workspace for assessment.",
  },
  {
    number: "02",
    title: "Process & Retrieve",
    description: "Chunk and embed the document, then retrieve the most relevant passages semantically.",
  },
  {
    number: "03",
    title: "AI-Grounded Answer",
    description: "Receive a precise, source-backed answer grounded in the document content.",
  },
];

const capabilities = [
  {
    icon: "🔎",
    title: "Semantic Search",
    description: "Find the most relevant passages using vector-based retrieval and meaning-aware matching.",
  },
  {
    icon: "⚡",
    title: "FAISS Retrieval",
    description: "Use efficient similarity search to surface meaningful document chunks quickly.",
  },
  {
    icon: "🧠",
    title: "Grounded AI Answers",
    description: "Generate responses that are anchored to the document context rather than generic output.",
  },
  {
    icon: "📚",
    title: "Source Evidence",
    description: "Review supporting excerpts and source metadata to validate the reasoning behind each answer.",
  },
];

function Home() {
  return (
    <main className="home-page">
      <section className="home-hero">
        <span className="home-hero__label">Document Intelligence</span>
        <h1>AI-Powered Document Assessment</h1>
        <p className="home-hero__subtitle">
          Ask questions and receive grounded answers from uploaded documents using a semantic retrieval pipeline designed for document understanding.
        </p>

        <div className="home-hero__actions">
          <Link to="/documents" className="primary-button">
            Open Assessment
          </Link>
        </div>
      </section>

      <section className="home-workflow" aria-labelledby="workflow-title">
        <div className="home-workflow__header">
          <h2 id="workflow-title">RAG Workflow</h2>
        </div>

        <div className="workflow-steps">
          {workflowSteps.map((step) => (
            <article key={step.number} className="workflow-step">
              <div className="workflow-step__number">{step.number}</div>
              <h3>{step.title}</h3>
              <p>{step.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="home-capabilities" aria-labelledby="capabilities-title">
        <div className="home-workflow__header">
          <h2 id="capabilities-title">System Capabilities</h2>
        </div>

        <div className="home-capabilities__grid">
          {capabilities.map((capability) => (
            <article key={capability.title} className="capability-card">
              <div className="capability-card__icon" aria-hidden="true">
                {capability.icon}
              </div>
              <h3>{capability.title}</h3>
              <p>{capability.description}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

export default Home;