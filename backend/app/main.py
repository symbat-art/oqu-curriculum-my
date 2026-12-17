"""FastAPI entrypoint for OquPulse — Data-Driven Curriculum Copilot."""

from __future__ import annotations

from typing import Optional
from urllib.parse import quote
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.config import DEFAULT_BASELINE_TOLERANCE, DEFAULT_MASTERY_THRESHOLD, FALLBACK_MODE, GEMINI_MODEL
from app.schemas import (
    CompareEditionsResponse,
    DataQualityReport,
    DatasetPreviewResponse,
    MethodologistPackRequest,
    MethodologistPackResponse,
    OverviewResponse,
    RebalanceRequest,
    RebalanceResponse,
    TaskItem,
    TaskMapRequest,
    TaskMapResponse,
)
from app.services.ai_copilot import generate_methodologist_pack, map_task_to_tup
from app.services.data_guard import DataValidationError, DatasetStore
from app.services.rebalancer import compute_rebalance
from app.services.stats_engine import compute_edition_comparison, compute_overview


app = FastAPI(
    title="OquPulse Curriculum Copilot API",
    version="0.1.0",
    description="Deterministic MODO/SOR statistical engine + AI methodologist copilot for Kazakhstan schools.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = DatasetStore()


@app.get("/api/v1/health")
def health_check() -> dict:
    return {
        "status": "ok",
        "service": "oqupulse-backend",
        "dataset_source": store.active_source_name,
        "rows": int(len(store.active_df)),
        "students": int(store.active_df["student_id"].nunique()),
        "gemini_model": GEMINI_MODEL,
        "fallback_mode": FALLBACK_MODE,
    }


@app.get("/api/v1/overview", response_model=OverviewResponse)
def get_overview(
    threshold: float = Query(default=DEFAULT_MASTERY_THRESHOLD, ge=40.0, le=85.0),
) -> OverviewResponse:
    return compute_overview(
        df=store.active_df,
        meta=store.tup_meta,
        source_name=store.active_source_name,
        threshold=threshold,
    )


@app.get("/api/v1/compare-editions", response_model=CompareEditionsResponse)
def get_compare_editions(
    goal_code: str = Query(default="5.1.2.16"),
    baseline_tol: float = Query(default=DEFAULT_BASELINE_TOLERANCE, ge=1.0, le=20.0),
    threshold: float = Query(default=DEFAULT_MASTERY_THRESHOLD, ge=40.0, le=85.0),
    edition_a: Optional[str] = Query(default=None),
    edition_b: Optional[str] = Query(default=None),
) -> CompareEditionsResponse:
    try:
        return compute_edition_comparison(
            df=store.active_df,
            meta=store.tup_meta,
            goal_code=goal_code,
            baseline_tol=baseline_tol,
            threshold=threshold,
            edition_a=edition_a,
            edition_b=edition_b,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/rebalance", response_model=RebalanceResponse)
def post_rebalance(req: RebalanceRequest) -> RebalanceResponse:
    try:
        return compute_rebalance(
            df=store.active_df,
            meta=store.tup_meta,
            donor_goal=req.donor_goal,
            target_goal=req.target_goal,
            hours_delta=req.hours_delta,
            custom_allocations=req.custom_allocations,
            threshold=req.threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/tasks", response_model=list[TaskItem])
def get_sample_tasks() -> list[TaskItem]:
    return [TaskItem(**item) for item in store.sample_tasks]


@app.post("/api/v1/ai/map-task", response_model=TaskMapResponse)
async def post_map_task(req: TaskMapRequest) -> TaskMapResponse:
    return await map_task_to_tup(
        task_text=req.task_text,
        lang=req.lang,
        goals_meta=store.tup_meta,
    )


@app.post("/api/v1/ai/methodologist-pack", response_model=MethodologistPackResponse)
async def post_methodologist_pack(req: MethodologistPackRequest) -> MethodologistPackResponse:
    try:
        overview = compute_overview(
            df=store.active_df,
            meta=store.tup_meta,
            source_name=store.active_source_name,
            threshold=req.threshold,
        )
        comparison = compute_edition_comparison(
            df=store.active_df,
            meta=store.tup_meta,
            goal_code=req.target_goal,
            baseline_tol=req.baseline_tol,
            threshold=req.threshold,
        )
        rebalance = compute_rebalance(
            df=store.active_df,
            meta=store.tup_meta,
            donor_goal=req.donor_goal,
            target_goal=req.target_goal,
            hours_delta=req.hours_delta,
            custom_allocations=req.custom_allocations,
            threshold=req.threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return await generate_methodologist_pack(
        lang=req.lang,
        overview=overview,
        comparison=comparison,
        rebalance=rebalance,
    )


@app.get("/api/v1/dataset/preview", response_model=DatasetPreviewResponse)
def get_dataset_preview(
    class_name: Optional[str] = Query(default=None),
    goal_code: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=10, le=500),
) -> DatasetPreviewResponse:
    df = store.active_df
    if class_name:
        df = df[df["class_name"] == class_name]
    if goal_code:
        df = df[df["goal_code"] == goal_code]

    records = df.head(limit).to_dict(orient="records")
    return DatasetPreviewResponse(
        source_name=store.active_source_name,
        quality=store.active_quality,
        total_matching_rows=int(len(df)),
        rows=records,
    )


@app.get("/api/v1/dataset/download")
def download_dataset() -> Response:
    csv_bytes = store.to_csv_bytes()
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            # RFC 5987: HTTP headers are latin-1 only, so non-ASCII names go into filename*
            "Content-Disposition": (
                f"attachment; filename=\"dataset.csv\"; filename*=UTF-8''{quote(store.active_source_name)}"
            )
        },
    )


@app.post("/api/v1/dataset/upload", response_model=DataQualityReport)
async def upload_dataset(file: UploadFile = File(...)) -> DataQualityReport:
    content = await file.read()
    try:
        return store.load_uploaded_csv(content, filename=file.filename or "uploaded.csv")
    except DataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/dataset/reset", response_model=DataQualityReport)
def reset_dataset() -> DataQualityReport:
    return store.reset_to_default()
