"""Pydantic schemas for CropDesk API."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., examples=["farmer", "officer"])
    password: str = Field(..., examples=["farmer123", "officer123"])


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=4, max_length=128)
    name: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="farmer")
    preferred_lang: str = Field(default="en")
    district: str = Field(default="Kolar, Karnataka")


class UserOut(BaseModel):
    id: str
    username: str
    name: str
    role: str
    preferred_lang: str
    district: Optional[str] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ImageQualityOut(BaseModel):
    width: int
    height: int
    laplacian_variance: float
    mean_brightness: float
    leaf_coverage_pct: float
    is_blurry: bool
    is_exposure_issue: bool
    is_non_plant: bool
    quality_score: float
    issues: List[str] = []


class CitationOut(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    source_org: str
    section_or_page: str
    verbatim_quote: str


class PossibleCauseOut(BaseModel):
    cause_name: str
    pathogen_or_factor: str
    likelihood_rank: int
    confidence: float
    supporting_visual_evidence: List[str] = []
    supporting_context_evidence: List[str] = []
    recommended_actions: List[str] = []
    approved_chemicals: List[str] = []
    ppe_instructions: str = ""
    waiting_period_phi: str = ""
    citations: List[CitationOut] = []


class CaseCardOut(BaseModel):
    id: str
    farmer_id: str
    farmer_name: Optional[str] = None
    parent_case_id: Optional[str] = None
    status: str
    crop_type: Optional[str] = None
    crop_age_days: Optional[int] = None
    growth_stage: Optional[str] = None
    language: str
    district: Optional[str] = None
    farmer_notes: Optional[str] = None
    image_url: str
    video_url: Optional[str] = None
    image_quality: ImageQualityOut
    audio_url: Optional[str] = None
    transcript_native: Optional[str] = None
    transcript_en: Optional[str] = None
    weather_context: Dict[str, Any] = {}
    visible_symptoms: Dict[str, Any] = {}
    confidence_score: float = 0.0
    escalation_reasons: List[str] = []
    assistant_questions: List[str] = []
    possible_causes: List[PossibleCauseOut] = []
    draft_advisory_en: Optional[str] = None
    draft_advisory_localized: Optional[str] = None
    approved_advisory_en: Optional[str] = None
    approved_advisory_localized: Optional[str] = None
    advisory_audio_url: Optional[str] = None
    safety_metadata: Dict[str, Any] = {}
    officer_id: Optional[str] = None
    officer_notes: Optional[str] = None
    approved_at: Optional[str] = None
    created_at: str
    updated_at: str
    audit_logs: List[Dict[str, Any]] = []


class ApproveCaseIn(BaseModel):
    approved_advisory_en: str = Field(..., min_length=10)
    selected_causes: Optional[List[str]] = None
    officer_notes: Optional[str] = ""
    target_language: Optional[str] = None


class RequestReuploadIn(BaseModel):
    reason: str = Field(..., min_length=5)


class AskCaseIn(BaseModel):
    question: str = Field(..., min_length=2)
    language: str = "en"


class AskCaseOut(BaseModel):
    answer: str
    refused: bool
    refusal_reason: Optional[str] = None
    citations: List[CitationOut] = []
    safety_notes: List[str] = []


class ClarifyCaseIn(BaseModel):
    crop_age_days: Optional[int] = None
    growth_stage: Optional[str] = None
    observed_weather: Optional[str] = None
    irrigation_method: Optional[str] = None
    answer_notes: Optional[str] = None
    language: str = "en"
