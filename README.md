# RAG Document Assessment

## Overview

This project is a Retrieval-Augmented Generation (RAG) document assessment application that allows users to upload a PDF, index the document content, ask natural-language questions, and receive grounded answers based on the uploaded document content.

The system supports:

1. PDF upload from a web interface
2. PDF validation and text extraction
3. Document chunking with source metadata
4. Vector embedding generation with Google Gemini
5. FAISS vector-store creation and updates
6. Semantic retrieval of relevant chunks
7. Grounded answer generation from retrieved context
8. Document assessment against criteria using the same retrieval pipeline

## Problem Statement

Users often need to find specific information inside long PDF documents without manually scanning every page. This application provides a practical workflow for indexing document content, searching it semantically, and generating evidence-based answers grounded in the uploaded files.

## Key Features

- PDF upload and validation
- PDF text extraction with page-level metadata
- Document chunking while preserving source metadata
- Gemini embedding generation
- FAISS index creation and active vector-store updates
- Semantic retrieval using query embeddings
- Grounded answer generation from relevant retrieved chunks
- Source evidence and retrieved chunk metadata in responses
- Document assessment against multiple evaluation criteria
- React + Vite frontend for upload and question answering
- FastAPI backend with CORS enabled for local development

## System Architecture

```text
Frontend (React + Vite)
        |
        | HTTP
        v
FastAPI Backend
   |       |
   |       |
   v       v
Upload    Ask / Assess
   |       |
   v       v
PDF Extraction  RAG Pipeline
   |             |
   v             v
Chunking   FAISS Vector Store
   |             |
   v             v
Gemini Embeddings  Semantic Retrieval
   |             |
   v             v
Active Index  Grounded Answer Generation
   |             |
   v             v
Frontend Response
```

## RAG Pipeline

The pipeline implemented in the project follows this flow:

1. Extract text from the uploaded PDF
2. Split the extracted pages into searchable chunks
3. Generate vector embeddings for each chunk using Google Gemini
4. Create or update the active FAISS index and metadata store
5. Embed the user's query
6. Retrieve the most relevant chunks using FAISS similarity search
7. Pass the retrieved chunks as context to the generation model
8. Return a grounded answer and supporting source metadata to the frontend

The code stores metadata such as document name, page number, chunk identity, and text so answers can be tied to source evidence.

## Document Upload Flow

The website flow is:

Website
→ POST /upload
→ PDF validation
→ temporary local file handling
→ PDF text extraction
→ document chunking
→ Gemini embeddings
→ FAISS index creation/update
→ active vector store saved
→ upload success status returned to frontend

The backend keeps the existing vector store intact unless the new upload succeeds fully.

## Question Answering Flow

The live question-answer flow is:

User enters question
→ frontend POST /ask
→ backend loads active FAISS index and metadata
→ query embedding generated
→ semantic retrieval of top-k relevant chunks
→ grounded answer generation
→ JSON response returned to frontend
→ answer rendered visibly in the UI

The actual /ask request body used by the frontend is:

```json
{
  "question": "What is the main purpose of this document?",
  "top_k": 5
}
```

The backend response includes:

```json
{
  "question": "What is the main purpose of this document?",
  "answer": "Generated answer text",
  "sources": [],
  "retrieved_chunks": []
}
```

## Document Assessment

The project includes a document assessment capability that evaluates one or more criteria against the uploaded document. The assessment endpoint takes a list of criteria with paired questions and uses the same retrieval + answer-generation flow to classify each item as one of the following states:

- FOUND
- PARTIALLY_FOUND
- NOT_FOUND
- ERROR

This status is returned in the assessment report along with the generated answers and evidence metadata.

## Technology Stack

### Backend
- Python
- FastAPI
- Pydantic
- Google GenAI SDK
- FAISS
- PyMuPDF
- python-dotenv

### Frontend
- React
- Vite
- JavaScript
- CSS

### AI / RAG Components
- Google Gemini embedding generation
- Google Gemini grounded answer generation
- FAISS semantic retrieval
- Retrieval-Augmented Generation workflow

## Project Structure

```text
RAG_Document-Assessment-
├── .gitignore
├── .env
├── README.md
├── requirements.txt
├── main.py
├── pdf_processor.py
├── document_chunker.py
├── embeddings.py
├── vector_store.py
├── retriever.py
├── llm.py
├── rag_pipeline.py
├── document_assessor.py
├── documents/
├── vector_store/
├── frontend/
│   ├── package.json
│   ├── .gitignore
│   ├── vite.config.js
│   ├── public/
│   └── src/
│       ├── App.jsx
│       ├── main.jsx
│       ├── App.css
│       ├── index.css
│       ├── components/
│       └── pages/
├── test_pdf.py
├── test_chunker.py
├── test_embeddings.py
├── test_vector_store.py
├── test_retriever.py
├── test_llm.py
├── test_rag_pipeline.py
├── test_api.py
├── test_document_assessor.py
├── test_output.txt
├── test_retriever_output.txt
└── final_test.txt
```

## Installation and Setup

### Prerequisites

- Python 3.x
- Node.js and npm
- A Google Gemini API key
- Access to a local Windows PowerShell or similar shell

### Clone the Repository

```bash
git clone <repository-url>
cd RAG_Document-Assessment-
```

### Create and Activate a Virtual Environment (Windows PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### Install Backend Dependencies

```powershell
pip install -r requirements.txt
```

### Environment Variables

The project uses a Gemini API key via a local `.env` file.

Create a safe environment file from the provided template:

```powershell
Copy-Item .env.example .env
```

Then update `.env` with your own key:

```dotenv
GEMINI_API_KEY=your_gemini_api_key_here
```

Do not commit `.env` or any real secret value.

Optional backend settings (set them in `.env` locally or in the Render service's Environment tab):

| Variable | Default | Purpose |
|---|---|---|
| `ALLOWED_ORIGINS` | localhost:5173, 127.0.0.1:5173 and `https://rag-document-assessment-frontend.onrender.com` | Comma-separated browser origins allowed by CORS |
| `MAX_UPLOAD_MB` | `10` | Largest PDF accepted by `/upload`; larger files get HTTP 413 |
| `GEMINI_GENERATION_MODEL` | `gemini-3.6-flash` | Gemini model used to write answers |
| `GEMINI_THINKING_LEVEL` | `low` | Gemini thinking level; empty string uses the model default (slower) |
| `RELEVANCE_THRESHOLD` | `0.8` | FAISS distance cutoff; if no chunk passes, the closest chunks are still sent to Gemini |
| `ASSESS_MAX_WORKERS` | `4` | How many assessment criteria are answered in parallel |
| `SUPABASE_URL` | unset | Supabase project URL. When set, `/upload`, `/ask`, `/assess` and `/me` require a signed-in user (`Authorization: Bearer <token>`); when unset, auth is off |
| `SUPABASE_PUBLISHABLE_KEY` | unset | Supabase publishable (anon) key. Lets the backend check legacy HS256 tokens by asking Supabase; set it alongside `SUPABASE_URL` |
| `SUPABASE_JWT_SECRET` | unset | Optional, legacy HS256 projects only: checks tokens locally instead of asking Supabase. Asymmetric-key tokens are checked via the project's public JWKS |
| `DATA_DIR` | project folder | Where each signed-in user's library is saved (`<DATA_DIR>/users/<user id>/docs/<document id>/`). On Render, set it to the persistent disk's mount path, e.g. `/var/data` |
| `MAX_DOCUMENTS` | `20` | Most PDFs one user can keep in their library; another upload gets HTTP 409 until one is deleted |

### Accounts (login and signup)

Accounts use Supabase Auth only (no app data is stored in Supabase). The frontend signs users in with the Supabase JS client and sends the access token to the backend, which verifies it in `auth.py`. Passwords never reach this backend.

1. Create a Supabase project and enable the Email provider (Authentication → Sign In / Providers).
2. In Authentication → URL Configuration, set the Site URL to the frontend URL and add `<frontend URL>/login` to the redirect URLs.
3. Backend (Render web service): set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`.
4. Frontend (Render static site): set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` (Project Settings → API), then redeploy. Never use the `service_role` key in the frontend.

Run the auth tests with `python -m pytest test_auth.py` (no network or Gemini key needed).

### Per-user documents and persistent storage

When sign-in is on, each user has their own document library in `<DATA_DIR>/users/<Supabase user id>/docs/` (see `user_store.py`). Every uploaded PDF becomes its own document there (`index.faiss`, `metadata.pkl`, `info.json`), so uploading adds to the library instead of replacing it. `GET /documents` lists the user's PDFs and `DELETE /documents/{id}` removes one. `/ask`, `/ask/stream` and `/assess` take an optional `document_ids` list; without it they search every document in the library, and the chosen documents' chunks are ranked together, so each source names its document and page. A user with no documents gets HTTP 404 with "Upload a PDF on the Documents page first". A user's index from the older one-index layout is moved into the library automatically the first time it is used. When sign-in is off, the library lives in the project's `vector_store/docs/` folder.

Render's free plan wipes the server's disk on every restart and redeploy, and free services can't attach a disk. To keep uploads:

1. In the Render backend service, change the instance type to Starter (or higher).
2. Add a disk (Disks → Add Disk): mount path `/var/data`, size 1 GB.
3. In Environment, set `DATA_DIR=/var/data` and save (Render redeploys).

Run the storage tests with `python -m pytest test_user_store.py`.

### Install Frontend Dependencies

```powershell
cd frontend
npm install
```

### Start the Backend

From the project root:

```powershell
uvicorn main:app --reload
```

The backend runs at:

- http://127.0.0.1:8000
- API docs: http://127.0.0.1:8000/docs

### Start the Frontend

From the frontend folder:

```powershell
npm run dev
```

The Vite frontend runs at the standard local development site:

- http://localhost:5173

## API Documentation

### GET /

Purpose: Return service metadata and endpoint overview.

Response example:

```json
{
  "message": "Welcome to the RAG Document Assessment API",
  "service": "RAG Document Assessment API",
  "endpoints": {
    "health": "/health",
    "ask": "/ask",
    "assess": "/assess",
    "upload": "/upload"
  }
}
```

### GET /health

Purpose: Check whether the backend service is running.

Response:

```json
{
  "status": "healthy",
  "service": "RAG Document Assessment API"
}
```

### POST /upload

Purpose: Upload a PDF, process it, and rebuild the active vector store.

Request format: multipart/form-data

Field:

```text
file
```

Notes:
- file must be a PDF
- empty files are rejected
- invalid or corrupt PDF files are rejected with a clear error response

Success response example:

```json
{
  "success": true,
  "document_name": "sample.pdf",
  "chunks_created": 39,
  "status": "ready",
  "message": "PDF processed successfully and the active vector store was updated."
}
```

### POST /ask

Purpose: Ask a grounded question against the active indexed document corpus.

Request body:

```json
{
  "question": "What is an RJ45 connector?",
  "top_k": 5
}
```

Response fields:
- `question`: original question
- `answer`: grounded answer generated from the retrieved context
- `sources`: deduplicated source metadata
- `retrieved_chunks`: relevant chunk metadata including document, page, text, and distance

Example response:

```json
{
  "question": "What is an RJ45 connector?",
  "answer": "RJ45 is the standard connector used for Ethernet networking.",
  "sources": [],
  "retrieved_chunks": [
    {
      "rank": 1,
      "chunk_id": "sample_p1_c1",
      "document": "sample.pdf",
      "page_number": 1,
      "chunk_index": 1,
      "text": "RJ45 is the most widely used connector for Ethernet networking.",
      "distance": 0.8347
    }
  ]
}
```

### POST /assess

Purpose: Evaluate a document against multiple assessment criteria.

Request body:

```json
{
  "criteria": [
    {
      "criterion": "RJ45 connector information",
      "question": "What is an RJ45 connector?"
    }
  ],
  "top_k": 5
}
```

Response example:

```json
{
  "total_criteria": 1,
  "found": 1,
  "partially_found": 0,
  "not_found": 0,
  "errors": 0,
  "assessment_results": [
    {
      "criterion": "RJ45 connector information",
      "question": "What is an RJ45 connector?",
      "answer": "RJ45 is the standard connector used for Ethernet networking.",
      "status": "FOUND",
      "sources": [],
      "evidence": [],
      "error": null
    }
  ]
}
```

## How to Use the Application

### 1. Start the Backend

Run the backend from the project root:

```powershell
uvicorn main:app --reload
```

### 2. Start the Frontend

Run the frontend from the frontend folder:

```powershell
cd frontend
npm run dev
```

### 3. Upload a PDF

Open the frontend in the browser and upload a valid PDF. The backend validates the file, extracts its text, chunks the content, generates embeddings, and updates the active FAISS index.

### 4. Wait for Processing

The app processes the uploaded document in the following sequence:
- text extraction
- chunking
- embedding generation
- active vector-store rebuild

### 5. Ask Questions

After upload succeeds, ask a question about the uploaded document, for example:

- What is the purpose of the document?
- What is an RJ45 connector?
- What is the difference between T568A and T568B?

### 6. Review the Answer

The frontend renders the grounded answer returned from the backend and displays supporting source and retrieved-chunk information when available.

### 7. Run Document Assessment

Use the assessment interface to evaluate criteria against the same uploaded document and review the summary of FOUND, PARTIALLY_FOUND, NOT_FOUND, and ERROR results.

## Testing

The repository includes several Python validation scripts. These are used for document processing, retrieval, embeddings, assessment, and API checks.

Examples:

```powershell
python test_pdf.py
python test_chunker.py
python test_embeddings.py
python test_vector_store.py
python test_retriever.py
python test_llm.py
python test_rag_pipeline.py
python test_document_assessor.py
python test_api.py
```

Frontend build validation:

```powershell
cd frontend
npm run build
```

Backend syntax validation:

```powershell
python -m py_compile main.py
```

## Environment and Generated Files

### Not committed

The following should not be committed to version control:

- `.env`
- `venv/`
- `__pycache__/`
- frontend `node_modules/`
- temporary uploaded files
- runtime-generated cache files where appropriate

### Vector store behavior

The active local FAISS index is stored under:

- `vector_store/index.faiss`
- `vector_store/metadata.pkl`

These files represent the currently active document index and may be regenerated whenever a new PDF is uploaded and successfully indexed.

## Limitations and Future Improvements

The current application is functional as implemented, but the following are not part of the current feature set and are clearly future enhancements rather than existing capabilities:

- multi-user authentication
- persistent document database storage
- background indexing jobs
- conversation history
- multiple-document management
- user roles and access control
- cloud deployment or containerization
- more advanced citation UI and document analytics

## Final Notes

This project is a working local RAG application focused on document assessment and grounded question answering for uploaded PDFs. It combines a FastAPI backend, Google Gemini AI services, a FAISS vector store, and a React frontend in a simple, end-to-end workflow suitable for local development and project submission review.

## Hybrid Search and Reranking

Ask, streaming Ask and Assessment retrieve chunks with `hybrid_search.py`:

1. **Semantic**: the question's Gemini embedding is searched in FAISS.
2. **Keyword**: BM25 scores every chunk of the chosen documents for the question's words (exact terms such as `T568B`, `tracert`, `arp -a`).
3. **Fusion**: Reciprocal Rank Fusion merges the two candidate lists.
4. **Rerank**: candidates are re-scored by semantic similarity, BM25 score and the share of question terms they contain, and the top `top_k` are sent to Gemini.

It needs no extra model or package. Settings (optional env vars): `RETRIEVAL_MODE` (`hybrid` default, `semantic`, `keyword`), `RERANK_SEMANTIC_WEIGHT` (0.55), `RERANK_KEYWORD_WEIGHT` (0.30), `RERANK_COVERAGE_WEIGHT` (0.15).

## Evaluation Dashboard

The **Evaluation** page runs a fixed test set (`eval/benchmark_cases.json`, 15 questions on the sample networking lab PDF whose index ships in `eval/benchmark/`) and shows:

- Retrieval hit rate, MRR and page recall for semantic, keyword and hybrid search side by side
- Answer accuracy (expected keywords present), "not found" accuracy for questions the document does not answer, citation accuracy and average answer time
- A question-by-question table and a history of earlier runs

API: `GET /eval/benchmark`, `POST /eval/run` (`include_answers`, `top_k`; `test_set: "custom"` with `cases` and `document_ids` runs your own questions on your library), `GET /eval/results`. Runs are saved as `eval_runs.json` in the user's library folder. `EVAL_MAX_WORKERS` (default 3) limits parallel Gemini calls.
