import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import "./Home.css";

const workflowSteps = [
  {
    number: "01",
    title: "Upload your PDFs",
    description: "Add reports, policies or scanned papers to your private library. Scanned pages are read with OCR.",
  },
  {
    number: "02",
    title: "Process & retrieve",
    description: "Each document is chunked and embedded, then hybrid keyword + semantic search finds the passages that matter.",
  },
  {
    number: "03",
    title: "Get grounded answers",
    description: "Answers stream in as they are written, with numbered citations that open the exact page they came from.",
  },
];

const capabilities = [
  {
    icon: "⚡",
    title: "Streaming answers",
    description: "Watch the answer appear as it is generated instead of waiting for the whole response.",
  },
  {
    icon: "🔗",
    title: "Clickable citations",
    description: "Every claim links to its source passage, with the matching sentence highlighted.",
  },
  {
    icon: "📚",
    title: "Multi-document library",
    description: "Keep several PDFs and choose which ones each question or assessment searches.",
  },
  {
    icon: "🖨️",
    title: "OCR for scanned PDFs",
    description: "Image-only pages are read automatically, so scanned documents can be searched too.",
  },
  {
    icon: "📋",
    title: "Criteria assessments",
    description: "Score a document against your own criteria and download the report as PDF or CSV.",
  },
  {
    icon: "🔎",
    title: "Hybrid search",
    description: "Keyword (BM25) and semantic (FAISS) results are fused and reranked for better recall.",
  },
  {
    icon: "📈",
    title: "Evaluation dashboard",
    description: "Benchmark retrieval quality and compare search modes on a fixed set of test questions.",
  },
  {
    icon: "🔒",
    title: "Private by account",
    description: "Sign in to keep your own library. Your documents are only searched for your questions.",
  },
];

function Home() {
  const { authConfigured, user } = useAuth();
  const needsAccount = authConfigured && !user;

  return (
    <main className="home-page">
      <section className="home-hero">
        <div className="home-hero__copy">
          <span className="home-hero__label">Document Intelligence</span>
          <h1>Ask your documents. Get answers you can check.</h1>
          <p className="home-hero__subtitle">
            Upload PDFs, ask questions in plain language and run criteria assessments. Every answer is grounded in your
            documents and cites the page it came from.
          </p>

          <div className="home-hero__actions">
            {needsAccount ? (
              <>
                <Link to="/signup" className="primary-button">
                  Get started free
                </Link>
                <Link to="/login" className="secondary-button">
                  Sign in
                </Link>
              </>
            ) : (
              <>
                <Link to="/documents" className="primary-button">
                  Open workspace
                </Link>
                <Link to="/assessment" className="secondary-button">
                  Run an assessment
                </Link>
              </>
            )}
          </div>

          <ul className="home-hero__points">
            <li>PDF and scanned PDF</li>
            <li>Cited, page-level sources</li>
            <li>PDF and CSV reports</li>
          </ul>
        </div>

        <div className="home-preview" aria-hidden="true">
          <div className="home-preview__bar">
            <span />
            <span />
            <span />
          </div>
          <p className="home-preview__question">What notice period does the contract require?</p>
          <div className="home-preview__answer">
            <p>
              Either party may end the agreement with <strong>30 days&apos; written notice</strong>
              <sup className="home-preview__cite">1</sup>, and notice must be sent to the registered address
              <sup className="home-preview__cite">2</sup>.
            </p>
          </div>
          <div className="home-preview__sources">
            <div className="home-preview__source">
              <span className="home-preview__badge">1</span>
              <span>Service_Agreement.pdf · page 4</span>
            </div>
            <div className="home-preview__source">
              <span className="home-preview__badge">2</span>
              <span>Service_Agreement.pdf · page 11</span>
            </div>
          </div>
        </div>
      </section>

      <section className="home-workflow" aria-labelledby="workflow-title">
        <div className="home-workflow__header">
          <span className="home-section-label">How it works</span>
          <h2 id="workflow-title">From PDF to grounded answer in three steps</h2>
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
          <span className="home-section-label">Features</span>
          <h2 id="capabilities-title">Everything you need to review documents</h2>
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

      <section className="home-cta">
        <h2>Ready to assess your first document?</h2>
        <p>Upload a PDF and ask your first question in under a minute.</p>
        <Link to={needsAccount ? "/signup" : "/documents"} className="primary-button">
          {needsAccount ? "Create your account" : "Upload a PDF"}
        </Link>
      </section>

      <footer className="home-footer">
        <span>RAG Document Assessment</span>
        <nav aria-label="Footer">
          <Link to="/documents">Documents</Link>
          <Link to="/assessment">Assessment</Link>
          <Link to="/evaluation">Evaluation</Link>
        </nav>
      </footer>
    </main>
  );
}

export default Home;
