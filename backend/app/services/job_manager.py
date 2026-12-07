import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.config import DOWNLOADS_DIR, JOBS_DIR, OUTPUTS_DIR
from app.models import CreateJobRequest, GeneratedClip, JobRecord, JobStatus
from app.services.clip_finder import find_highlight_clips
from app.services.downloader import download_youtube_video
from app.services.editor import get_video_duration, render_clip
from app.services.transcriber import transcribe_video

_lock = threading.Lock()
_jobs_cache: Dict[str, JobRecord] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _save_job(job: JobRecord) -> None:
    job.updated_at = _now_iso()
    with _lock:
        _jobs_cache[job.id] = job
    job_file = JOBS_DIR / f"{job.id}.json"
    job_file.write_text(job.model_dump_json(indent=2), encoding="utf-8")


def _load_all_jobs() -> None:
    for job_file in JOBS_DIR.glob("*.json"):
        try:
            data = json.loads(job_file.read_text(encoding="utf-8"))
            job = JobRecord(**data)
            if job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
                job.status = JobStatus.FAILED
                job.error = "Job interrupted by server restart. Please try again."
                job.message = "Interrupted by server restart"
                job_file.write_text(job.model_dump_json(indent=2), encoding="utf-8")
            _jobs_cache[job.id] = job
        except Exception:
            continue


_load_all_jobs()


def list_jobs() -> List[JobRecord]:
    with _lock:
        jobs = list(_jobs_cache.values())
    return sorted(jobs, key=lambda j: j.created_at, reverse=True)


def get_job(job_id: str) -> Optional[JobRecord]:
    with _lock:
        return _jobs_cache.get(job_id)


def _update_status(job: JobRecord, status: JobStatus, progress: int, message: str) -> None:
    job.status = status
    job.progress = progress
    job.message = message
    _save_job(job)


def _run_job_pipeline(job_id: str, req: CreateJobRequest) -> None:
    job = get_job(job_id)
    if not job:
        return

    try:
        # 1. Acquire video
        if req.youtube_url:
            _update_status(job, JobStatus.DOWNLOADING, 10, "Downloading YouTube video...")
            video_path, title = download_youtube_video(
                req.youtube_url,
                DOWNLOADS_DIR / job_id,
                progress_callback=lambda pct, msg: _update_status(
                    job, JobStatus.DOWNLOADING, 10 + int(pct * 0.19), msg
                ),
            )
            job.source_title = title
            _save_job(job)
        elif req.uploaded_file_path:
            video_path = Path(req.uploaded_file_path)
            if not video_path.exists():
                raise FileNotFoundError(f"Uploaded video not found: {video_path}")
            job.source_title = video_path.stem
            _save_job(job)
        else:
            raise ValueError("Either youtube_url or uploaded_file_path must be provided.")

        total_duration = get_video_duration(video_path)

        # 2. Transcribe
        _update_status(job, JobStatus.TRANSCRIBING, 30, "Transcribing audio with Whisper...")
        segments = transcribe_video(
            video_path,
            total_duration=total_duration,
            progress_callback=lambda pct, msg: _update_status(
                job, JobStatus.TRANSCRIBING, 30 + int(pct * 0.24), msg
            ),
        )

        # 3. Find highlight clips with LLM
        _update_status(job, JobStatus.ANALYZING, 55, "Analyzing transcript with AI to pick best clips...")
        candidates = find_highlight_clips(
            segments=segments,
            total_duration=total_duration,
            num_clips=req.options.num_clips,
            min_duration=req.options.min_duration,
            max_duration=req.options.max_duration,
            llm_model_override=req.options.llm_model,
            source_title=job.source_title,
        )

        # 4. Render clips with FFmpeg
        job_output_dir = OUTPUTS_DIR / job_id
        job_output_dir.mkdir(parents=True, exist_ok=True)
        generated: List[GeneratedClip] = []

        total = max(1, len(candidates))
        for idx, cand in enumerate(candidates):
            pct = 65 + int((idx / total) * 30)
            _update_status(
                job,
                JobStatus.RENDERING,
                pct,
                f"Rendering clip {idx + 1} of {total}: {cand.title}",
            )
            clip_id = f"clip_{idx + 1}"
            filename = f"{clip_id}.mp4"
            out_path = job_output_dir / filename

            render_clip(
                source_video=video_path,
                output_video=out_path,
                start_time=cand.start_time,
                end_time=cand.end_time,
                aspect_ratio=req.options.aspect_ratio,
                caption_style=req.options.caption_style,
                caption_color=req.options.caption_color,
                caption_position=req.options.caption_position,
                segments=segments,
            )

            generated.append(
                GeneratedClip(
                    id=clip_id,
                    title=cand.title,
                    description=cand.description,
                    reason=cand.reason,
                    start_time=cand.start_time,
                    end_time=cand.end_time,
                    duration=round(cand.end_time - cand.start_time, 2),
                    aspect_ratio=req.options.aspect_ratio,
                    caption_style=req.options.caption_style,
                    file_url=f"/outputs/{job_id}/{filename}",
                    filename=filename,
                )
            )

        job.clips = generated
        _update_status(job, JobStatus.COMPLETED, 100, f"Generated {len(generated)} clips!")

    except Exception as exc:
        job.error = str(exc)
        _update_status(job, JobStatus.FAILED, job.progress, f"Failed: {exc}")


def create_and_start_job(req: CreateJobRequest) -> JobRecord:
    job_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    job = JobRecord(
        id=job_id,
        status=JobStatus.QUEUED,
        progress=0,
        message="Job queued",
        youtube_url=req.youtube_url,
        options=req.options,
        created_at=now,
        updated_at=now,
    )
    _save_job(job)

    thread = threading.Thread(target=_run_job_pipeline, args=(job_id, req), daemon=True)
    thread.start()
    return job
