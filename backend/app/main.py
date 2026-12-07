import shutil
import uuid
from typing import List
import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import DOWNLOADS_DIR, LLM_PROVIDER, OLLAMA_BASE_URL, OLLAMA_MODEL, OUTPUTS_DIR
from app.models import CreateJobRequest, JobRecord
from app.services.job_manager import create_and_start_job, get_job, list_jobs

app = FastAPI(title="ClipForge AI API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")


@app.get("/api/health")
def health_check():
    ollama_models: List[str] = []
    ollama_online = False
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            ollama_online = True
            ollama_models = [m["name"] for m in resp.json().get("models", [])]
    except Exception:
        pass

    return {
        "status": "ok",
        "llm_provider": LLM_PROVIDER,
        "default_ollama_model": OLLAMA_MODEL,
        "ollama_online": ollama_online,
        "ollama_models": ollama_models,
    }


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    upload_id = uuid.uuid4().hex[:12]
    upload_dir = DOWNLOADS_DIR / f"upload_{upload_id}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / (file.filename or "video.mp4")

    with dest.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {"uploaded_file_path": str(dest), "filename": dest.name}


@app.post("/api/jobs", response_model=JobRecord)
def create_job(req: CreateJobRequest):
    if not req.youtube_url and not req.uploaded_file_path:
        raise HTTPException(status_code=400, detail="Provide a YouTube URL or upload a video file.")
    return create_and_start_job(req)


@app.get("/api/jobs", response_model=List[JobRecord])
def get_jobs():
    return list_jobs()


@app.get("/api/jobs/{job_id}", response_model=JobRecord)
def get_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
