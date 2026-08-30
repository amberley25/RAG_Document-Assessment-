from typing import List, Optional

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from document_assessor import assess_document
from rag_pipeline import run_rag_pipeline


app = FastAPI(
    title="RAG Document Assessment API",
    version="1.0.0",
)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question to ask the RAG pipeline")
    top_k: int = Field(default=5, gt=0, description="Number of retrieved chunks to use")

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if value is None or not value.strip():
            raise ValueError("Question cannot be empty.")
        return value.strip()


class AssessmentCriterion(BaseModel):
    criterion: str = Field(..., min_length=1, description="Description of the assessment criterion")
    question: str = Field(..., min_length=1, description="Question to ask the RAG pipeline")

    @field_validator("criterion", "question")
    @classmethod
    def validate_text(cls, value: str, info) -> str:
        if value is None or not value.strip():
            raise ValueError(f"{info.field_name} cannot be empty.")
        return value.strip()


class AssessRequest(BaseModel):
    criteria: List[AssessmentCriterion] = Field(..., min_length=1, description="List of assessment criteria")
    top_k: int = Field(default=5, gt=0, description="Number of retrieved chunks to use per criterion")


@app.get("/")
def root() -> dict:
    """Return a welcome message and available API endpoints."""
    return {
        "message": "Welcome to the RAG Document Assessment API",
        "service": "RAG Document Assessment API",
        "endpoints": {
            "health": "/health",
            "ask": "/ask",
            "assess": "/assess",
        },
    }


@app.get("/health")
def health_check() -> dict:
    """Return service health status."""
    return {
        "status": "healthy",
        "service": "RAG Document Assessment API",
    }


@app.post("/ask")
def ask_question(payload: AskRequest) -> dict:
    """Ask a grounded question through the existing RAG pipeline."""
    try:
        result = run_rag_pipeline(question=payload.question, top_k=payload.top_k)
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid question: {str(exc)}",
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Vector store is unavailable: {str(exc)}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG pipeline failed: {str(exc)}",
        ) from exc


@app.post("/assess")
def assess_criteria(payload: AssessRequest) -> dict:
    """Assess a document against multiple criteria using the existing assessment module."""
    try:
        criteria_payload = [
            {"criterion": item.criterion, "question": item.question}
            for item in payload.criteria
        ]
        result = assess_document(criteria=criteria_payload, top_k=payload.top_k)
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid assessment criteria: {str(exc)}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document assessment failed: {str(exc)}",
        ) from exc
