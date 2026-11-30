from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ReferenceItem(BaseModel):
    id: str = ""
    raw_text: str = ""
    index: Optional[int] = None
    authors: List[str] = Field(default_factory=list)
    year: Optional[str] = None
    title: str = ""
    journal: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    url: str = ""
    publisher: str = ""
    entry_type: str = "article"  # article, book, conference, website
    tags: List[str] = Field(default_factory=list)
    notes: str = ""


class StyleScore(BaseModel):
    style_id: str
    style_name: str
    category: str  # author-date | numeric
    score: float  # 0-100
    in_text_score: float
    reference_score: float
    matched_signals: List[str] = Field(default_factory=list)
    mismatched_signals: List[str] = Field(default_factory=list)


class PerReferenceStyleMatch(BaseModel):
    index: int
    raw_text: str
    detected_style_id: str
    detected_style_name: str
    confidence: float
    matches_dominant: bool


class StyleDetectionResult(BaseModel):
    mode: str  # "auto" | "manual"
    selected_style_id: str
    selected_style_name: str
    confidence: float
    is_mixed_styles: bool = False
    mixed_warning: Optional[str] = None
    all_style_scores: List[StyleScore] = Field(default_factory=list)
    per_reference_styles: List[PerReferenceStyleMatch] = Field(default_factory=list)


class CrossrefVerificationItem(BaseModel):
    index: int
    raw_text: str
    status: str  # verified | mismatch | not_found | offline | error
    source_db: str = "Crossref"  # Crossref | OpenAlex | PubMed
    confidence: float = 0.0
    matched_doi: Optional[str] = None
    pmid: Optional[str] = None
    crossref_title: Optional[str] = None
    crossref_authors: List[str] = Field(default_factory=list)
    crossref_year: Optional[str] = None
    crossref_journal: Optional[str] = None
    crossref_volume: Optional[str] = None
    crossref_issue: Optional[str] = None
    crossref_pages: Optional[str] = None
    is_retracted: bool = False
    discrepancies: List[str] = Field(default_factory=list)
    message: str = ""


class RefCheckIssue(BaseModel):
    severity: str  # error | warning | info
    category: str  # missing_ref | uncited_ref | style_violation | duplicate | ordering | completeness
    message: str
    reference_index: Optional[int] = None
    snippet: Optional[str] = None
    suggestion: Optional[str] = None


class RefCheckResult(BaseModel):
    in_text_citations: List[Dict[str, Any]] = Field(default_factory=list)
    total_in_text: int = 0
    total_references: int = 0
    matched_count: int = 0
    missing_in_references: List[str] = Field(default_factory=list)
    uncited_references: List[int] = Field(default_factory=list)
    duplicate_pairs: List[List[int]] = Field(default_factory=list)
    issues: List[RefCheckIssue] = Field(default_factory=list)
    compliance_score: float = 100.0


class PaperpalSuggestion(BaseModel):
    severity: str  # warning | suggestion | info
    category: str  # tone | wordiness | repetition | readability | citation_integration | grammar
    sentence: str
    issue: str
    suggestion: str


class PreSubmissionCheck(BaseModel):
    item: str
    status: str  # pass | warn | fail | info
    detail: str


class PaperpalResult(BaseModel):
    language: str  # tr | en | mixed
    word_count: int
    sentence_count: int
    avg_sentence_length: float
    academic_tone_score: float
    readability_label: str
    suggestions: List[PaperpalSuggestion] = Field(default_factory=list)
    presubmission_checks: List[PreSubmissionCheck] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)


class FullAnalysisRequest(BaseModel):
    manuscript_text: str = ""
    references_text: str = ""
    citation_style: str = "auto"  # "auto" or style_id
    verify_crossref: bool = True
    run_paperpal: bool = True
    target_convert_style: Optional[str] = None


class FullAnalysisResponse(BaseModel):
    style_detection: StyleDetectionResult
    parsed_references: List[ReferenceItem]
    refcheck: RefCheckResult
    crossref: List[CrossrefVerificationItem] = Field(default_factory=list)
    paperpal: Optional[PaperpalResult] = None
    formatted_references: List[str] = Field(default_factory=list)
    formatted_style_id: str = ""
    formatted_style_name: str = ""
