"""Strict Pydantic v2 schemas for OquPulse API & Gemini Structured Outputs."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, StrictInt


StatusColor = Literal["critical", "warning", "strong"]
TrafficLight = Literal["green", "yellow", "red"]
ModoLevel = Literal["A", "B", "C"]
LangCode = Literal["ru", "kz"]


class NormativeSources(BaseModel):
    curriculum_order: dict
    modo_report_2024: dict


class ClassGoalMetric(BaseModel):
    class_name: str
    language: str
    textbook_edition: str
    n: int
    actual_hours: int
    mean_pre: float
    mean_post: float
    mean_gain: float
    mastery_rate: float
    mastered_count: int
    is_small_sample: bool


class GoalSummary(BaseModel):
    goal_code: str
    title_ru: str
    title_kz: str
    mastery_rate: float
    ci_low: float
    ci_high: float
    mastered_count: int
    sample_size: int
    mean_pre: float
    mean_post: float
    mean_gain: float
    review_hours_plan: int
    status: StatusColor
    is_defense_focus: bool = False
    is_donor_candidate: bool = False
    prerequisites: list[str] = Field(default_factory=list)
    unlocks: list[str] = Field(default_factory=list)
    at_risk_due_to_prereq: bool = False
    class_breakdown: list[ClassGoalMetric] = Field(default_factory=list)


class OverviewResponse(BaseModel):
    dataset_source: str
    total_students: int
    total_rows: int
    total_classes: int
    classes_summary: list[dict]
    threshold: float
    total_review_hours: int
    subject_ru: str
    subject_kz: str
    weekly_hours_grade5: int
    annual_hours_grade5: int
    normative_sources: NormativeSources
    goals: list[GoalSummary]


class NaiveEditionSummary(BaseModel):
    textbook_edition: str
    n: int
    classes_included: list[str]
    languages_included: list[str]
    mean_pre: float
    mean_post: float
    mean_gain: float
    mastery_rate: float
    actual_hours_range: str


class ClassComparisonMetric(BaseModel):
    class_name: str
    language: str
    textbook_edition: str
    n: int
    actual_hours: int
    mean_pre: float
    mean_post: float
    mean_gain: float
    gain_ci_low: float
    gain_ci_high: float
    efficiency_per_hour: float
    mastery_rate: float
    is_small_sample: bool


class FairMatchPair(BaseModel):
    pair_id: str
    language: str
    edition_1_class: ClassComparisonMetric
    edition_2_class: ClassComparisonMetric
    baseline_diff: float
    diff_gain: float
    diff_gain_ci_low: float
    diff_gain_ci_high: float
    p_value: float
    efficiency_diff: float
    hours_equal: bool
    small_sample_flag: bool
    winner_edition: str
    traffic_light: TrafficLight
    explanation_ru: str
    explanation_kz: str


class IsolatedClass(BaseModel):
    class_name: str
    language: str
    textbook_edition: str
    n: int
    actual_hours: int
    mean_pre: float
    mean_post: float
    mean_gain: float
    reason_codes: list[str]
    reason_ru: str
    reason_kz: str
    is_small_sample: bool


class LanguageStratumTrust(BaseModel):
    language: str
    classes: list[str]
    total_n: int
    editions_present: list[str]
    has_matched_pair: bool
    has_small_sample: bool
    traffic_light: TrafficLight
    summary_ru: str
    summary_kz: str


class LocoStressRow(BaseModel):
    dropped_class: str
    remaining_n: int
    naive_winner: str
    fair_match_pairs_count: int
    fair_match_winner: Optional[str]
    diff_gain: Optional[float]
    ci_low: Optional[float]
    ci_high: Optional[float]
    verdict_stable: bool
    note_ru: str
    note_kz: str


class CompareEditionsResponse(BaseModel):
    goal_code: str
    goal_title_ru: str
    goal_title_kz: str
    baseline_tolerance: float
    threshold: float
    naive_comparison: list[NaiveEditionSummary]
    naive_winner: str
    naive_post_winner: str
    naive_warnings_ru: list[str]
    naive_warnings_kz: list[str]
    class_metrics: list[ClassComparisonMetric]
    fair_match_pairs: list[FairMatchPair]
    fair_match_winner: Optional[str]
    fair_match_post_winner: Optional[str]
    post_score_reversal_detected: bool
    simpson_reversal_detected: bool
    independent_classes_count: int
    available_editions: list[str] = Field(default_factory=list)
    selected_editions: list[str] = Field(default_factory=list)
    matching_method: str = "hungarian_1to1"
    analysis_unit_ru: str = ""
    analysis_unit_kz: str = ""
    editions_warning_ru: Optional[str] = None
    editions_warning_kz: Optional[str] = None
    isolated_classes: list[IsolatedClass]
    language_strata: list[LanguageStratumTrust]
    overall_traffic_light: TrafficLight
    loco_stress_test: list[LocoStressRow]


class RebalanceRequest(BaseModel):
    donor_goal: Optional[str] = "5.1.2.17"
    target_goal: Optional[str] = "5.1.2.16"
    hours_delta: StrictInt = Field(default=1, ge=0, le=5)
    custom_allocations: Optional[dict[str, StrictInt]] = None
    threshold: float = Field(default=60.0, ge=40.0, le=85.0)


class GoalRebalanceRow(BaseModel):
    goal_code: str
    title_ru: str
    title_kz: str
    hours_before: int
    hours_after: int
    hours_diff: int
    mastery_before: float
    mastery_after: float
    mastery_diff: float
    mean_post_before: float
    mean_post_after: float
    students_gained: int
    status_before: StatusColor
    status_after: StatusColor


class ClassProjectionRow(BaseModel):
    class_name: str
    language: str
    textbook_edition: str
    n: int
    actual_hours: int
    efficiency_per_hour: float
    mastery_before: float
    mastery_after: float
    mean_post_before: float
    mean_post_after: float
    students_gained: int


class BorderlineStudent(BaseModel):
    student_id: str
    class_name: str
    language: str
    post_before: float
    post_after: float


class ScenarioSensitivity(BaseModel):
    alpha_low: float
    mastery_low: float
    students_low: int
    alpha_base: float
    mastery_base: float
    students_base: int
    alpha_high: float
    mastery_high: float
    students_high: int


class RebalanceResponse(BaseModel):
    total_hours_before: int
    total_hours_after: int
    budget_invariant_ok: bool
    threshold: float
    alpha_diminishing: float
    target_goal: str
    donor_goal: str
    goals_plan: list[GoalRebalanceRow]
    target_class_projections: list[ClassProjectionRow]
    borderline_students: list[BorderlineStudent] = Field(default_factory=list)
    deep_gap_count: int = 0
    sensitivity: Optional[ScenarioSensitivity] = None
    disclaimer_ru: str
    disclaimer_kz: str


class TaskItem(BaseModel):
    id: str
    task_text_ru: str
    task_text_kz: str
    goal_code: str
    modo_level: ModoLevel
    confidence: float
    rationale_ru: str
    rationale_kz: str


class TaskMapRequest(BaseModel):
    task_text: str = Field(min_length=4, max_length=1500)
    lang: LangCode = "ru"


class TaskMapResponse(BaseModel):
    goal_code: str
    goal_title_ru: str
    goal_title_kz: str
    modo_level: Literal["A", "B", "C", "N/A"]
    confidence: float
    rationale: str
    source: Literal["gemini", "offline_shield"]


class LessonStage(BaseModel):
    time_range: str
    title: str
    modo_level: str
    activity: str


class MethodologistPackRequest(BaseModel):
    lang: LangCode = "ru"
    donor_goal: str = "5.1.2.17"
    target_goal: str = "5.1.2.16"
    hours_delta: int = Field(default=1, ge=0, le=5)
    threshold: float = Field(default=60.0, ge=40.0, le=85.0)
    baseline_tol: float = Field(default=5.0, ge=1.0, le=15.0)
    custom_allocations: Optional[dict[str, int]] = None


class MethodologistPackResponse(BaseModel):
    lang: LangCode
    source: Literal["gemini", "offline_shield"]
    generated_at: str
    normative_header: str
    memo_title: str
    memo_summary: str
    key_findings: list[str]
    fairmatch_verdict: str
    ktp_decision: str
    lesson_title: str
    lesson_goal: str
    lesson_stages: list[LessonStage]
    verified_numbers: dict


class DataQualityReport(BaseModel):
    valid: bool
    rows: int
    students: int
    classes: list[str]
    goals: list[str]
    warnings: list[str]


class DatasetPreviewResponse(BaseModel):
    source_name: str
    quality: DataQualityReport
    total_matching_rows: int
    rows: list[dict]
