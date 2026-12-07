import json
import math
import re
import subprocess
from dataclasses import dataclass
from typing import List, Optional
import httpx

from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
)
from app.services.transcriber import TranscriptSegment, format_transcript_for_llm


@dataclass
class ClipCandidate:
    start_time: float
    end_time: float
    title: str
    description: str
    reason: str
    score: float = 5.0


def _fetch_youtube_reference_titles(topic: str, limit: int = 6) -> List[str]:
    """Search YouTube for popular titles on the same topic to guide title/description style."""
    clean_topic = re.sub(r"[|#\[\]\(\)]+", " ", topic or "").strip()
    clean_topic = " ".join(clean_topic.split()[:8])
    if not clean_topic:
        return []
    try:
        proc = subprocess.run(
            [
                "yt-dlp",
                "--no-update",
                "--flat-playlist",
                "--dump-single-json",
                f"ytsearch{limit}:{clean_topic} shorts",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
        titles = [str(e.get("title", "")).strip() for e in data.get("entries", []) if e.get("title")]
        return titles[:limit]
    except Exception:
        return []


def _build_prompt(
    transcript_text: str,
    num_clips: int,
    min_duration: int,
    max_duration: int,
    total_duration: float,
    reference_titles: Optional[List[str]] = None,
) -> str:
    ref_block = ""
    if reference_titles:
        joined = "\n".join(f"- {t}" for t in reference_titles)
        ref_block = f"""
Trending YouTube titles on this topic (study their curiosity hooks, energy, and style — do NOT copy them verbatim, adapt the style to each clip's actual content):
{joined}
"""

    return f"""You are an expert viral short-form video editor and YouTube Shorts strategist.
Analyze the following timestamped transcript excerpt from a video (total duration: {total_duration:.1f}s).
Select up to {num_clips} of the MOST engaging, funny, emotional, or high-value self-contained moments.
{ref_block}
Rules:
1. Each clip MUST be between {min_duration} and {max_duration} seconds long.
2. Start on a strong hook or opening line, and end on a natural punchline, payoff, or complete thought (never cut off mid-sentence).
3. Skip boring intros, channel plugs, silent filler, or repetitive small talk.
4. Clips must NOT overlap with each other.
5. Write a click-worthy YouTube Shorts "title" (max 70 chars) using curiosity, contrast, or emotional hooks inspired by top YouTube titles.
6. Write a ready-to-post YouTube "description" (1-2 engaging sentences summarizing the moment + 3-5 relevant hashtags including #Shorts).
7. Return ONLY a valid JSON array (no markdown fences, no commentary) of objects with these exact keys:
   - "start_time": number (exact seconds from the transcript)
   - "end_time": number (exact seconds from the transcript)
   - "title": viral YouTube Shorts title (max 70 chars)
   - "description": engaging YouTube description with hashtags
   - "reason": 1-sentence reason why this moment hooks viewers
   - "score": integer 1-10 rating how viral/engaging this clip is

Transcript:
{transcript_text}
"""


def _extract_json_array(raw_text: str) -> List[dict]:
    """Extract a JSON array from LLM output, handling markdown fences."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and "clips" in parsed and isinstance(parsed["clips"], list):
            return parsed["clips"]
    except json.JSONDecodeError:
        pass

    match = re.search(r"\[[\s\S]*\]", cleaned)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

    return []


def _call_ollama(prompt: str, model: str) -> str:
    url = f"{OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3},
    }
    with httpx.Client(timeout=180.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("response", "")


def _call_openai_compatible(prompt: str, model: str) -> str:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set.")
    url = f"{OPENAI_BASE_URL}/chat/completions"
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }
    with httpx.Client(timeout=120.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _call_gemini(prompt: str, model: str) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3},
    }
    with httpx.Client(timeout=120.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


def _fallback_clips(
    segments: List[TranscriptSegment],
    num_clips: int,
    min_duration: int,
    max_duration: int,
    total_duration: float,
) -> List[ClipCandidate]:
    """Deterministic fallback if LLM output cannot be parsed."""
    target = min(max(min_duration, (min_duration + max_duration) // 2), int(total_duration))
    if target <= 0:
        target = min(30, max(5, int(total_duration)))

    clips: List[ClipCandidate] = []
    if total_duration <= target:
        return [
            ClipCandidate(
                start_time=0.0,
                end_time=round(total_duration, 2),
                title="Highlight Clip 1",
                description="Watch this full highlight moment! #Shorts #Viral #MustWatch",
                reason="Full segment selected within target duration.",
            )
        ]

    step = max(1.0, (total_duration - target) / max(1, num_clips))
    for i in range(num_clips):
        start = round(min(i * step, max(0.0, total_duration - target)), 2)
        end = round(min(total_duration, start + target), 2)
        snippet = next((s.text for s in segments if s.start >= start), f"Highlight {i + 1}")
        clips.append(
            ClipCandidate(
                start_time=start,
                end_time=end,
                title=(snippet[:55] + "...") if len(snippet) > 55 else snippet,
                description=f"{snippet[:140]} #Shorts #Clips",
                reason="Auto-selected segment based on target clip duration.",
            )
        )
    return clips


def _chunk_segments(segments: List[TranscriptSegment], max_chars: int = 12000, max_chunks: int = 6) -> List[str]:
    """Split transcript segments into chunks covering the entire video."""
    chunks: List[str] = []
    current_lines: List[str] = []
    current_len = 0

    for seg in segments:
        line = f"[{seg.start:.1f}s - {seg.end:.1f}s] {seg.text}"
        if current_lines and current_len + len(line) + 1 > max_chars:
            chunks.append("\n".join(current_lines))
            current_lines = []
            current_len = 0
        current_lines.append(line)
        current_len += len(line) + 1

    if current_lines:
        chunks.append("\n".join(current_lines))

    if len(chunks) <= max_chunks:
        return chunks

    # Evenly sample across the full video timeline if very long
    step = (len(chunks) - 1) / (max_chunks - 1)
    return [chunks[round(i * step)] for i in range(max_chunks)]


def _snap_to_segments(
    start: float,
    end: float,
    segments: List[TranscriptSegment],
    min_duration: int,
    max_duration: int,
    total_duration: float,
) -> tuple[float, float]:
    """Snap clip boundaries to natural transcript segment edges within duration bounds."""
    if not segments:
        return start, end

    # Find segment closest to start
    start_seg = min(segments, key=lambda s: abs(s.start - start))
    snapped_start = start_seg.start

    # Find segment whose end is closest to target end while respecting [min_duration, max_duration]
    target_end = min(total_duration, max(snapped_start + min_duration, end))
    valid_ends = [
        s.end for s in segments
        if snapped_start + min_duration <= s.end <= min(total_duration, snapped_start + max_duration)
    ]
    if valid_ends:
        snapped_end = min(valid_ends, key=lambda e: abs(e - target_end))
    else:
        snapped_end = min(total_duration, max(snapped_start + min_duration, min(snapped_start + max_duration, end)))

    return round(max(0.0, snapped_start), 2), round(min(total_duration, snapped_end), 2)


def _overlaps(a: ClipCandidate, b: ClipCandidate, threshold: float = 0.25) -> bool:
    inter = max(0.0, min(a.end_time, b.end_time) - max(a.start_time, b.start_time))
    shorter = max(1.0, min(a.end_time - a.start_time, b.end_time - b.start_time))
    return (inter / shorter) > threshold


def find_highlight_clips(
    segments: List[TranscriptSegment],
    total_duration: float,
    num_clips: int,
    min_duration: int,
    max_duration: int,
    llm_model_override: Optional[str] = None,
    source_title: Optional[str] = None,
) -> List[ClipCandidate]:
    """Use configured LLM to select highlight clips across the full transcript."""
    if total_duration <= 0:
        raise ValueError("Video duration must be positive.")

    transcript_text = format_transcript_for_llm(segments)
    if not transcript_text.strip():
        return _fallback_clips(segments, num_clips, min_duration, max_duration, total_duration)

    topic_query = source_title or (segments[0].text[:80] if segments else "")
    reference_titles = _fetch_youtube_reference_titles(topic_query, limit=6)

    chunks = _chunk_segments(segments)
    per_chunk_clips = max(2, math.ceil(num_clips / max(1, len(chunks))) + 1)

    all_candidates: List[ClipCandidate] = []
    for chunk_text in chunks:
        prompt = _build_prompt(
            chunk_text,
            per_chunk_clips,
            min_duration,
            max_duration,
            total_duration,
            reference_titles=reference_titles,
        )
        raw_output = ""
        try:
            if LLM_PROVIDER == "ollama":
                raw_output = _call_ollama(prompt, llm_model_override or OLLAMA_MODEL)
            elif LLM_PROVIDER == "openai_compatible":
                raw_output = _call_openai_compatible(prompt, llm_model_override or OPENAI_MODEL)
            elif LLM_PROVIDER == "gemini":
                raw_output = _call_gemini(prompt, llm_model_override or GEMINI_MODEL)
            else:
                raw_output = _call_ollama(prompt, llm_model_override or OLLAMA_MODEL)
        except Exception:
            continue

        for item in _extract_json_array(raw_output):
            try:
                start = max(0.0, float(item.get("start_time", 0)))
                end = min(total_duration, float(item.get("end_time", 0)))
                if end <= start:
                    continue

                dur = end - start
                if dur < min_duration:
                    end = min(total_duration, start + min_duration)
                elif dur > max_duration:
                    end = start + max_duration

                start, end = _snap_to_segments(start, end, segments, min_duration, max_duration, total_duration)
                if end - start < 3.0:
                    continue

                score = float(item.get("score", 5))
                clip_title = str(item.get("title") or f"Clip {len(all_candidates) + 1}")[:80]
                clip_desc = str(
                    item.get("description")
                    or f"{clip_title} — Watch till the end! #Shorts #Viral"
                )[:350]
                all_candidates.append(
                    ClipCandidate(
                        start_time=start,
                        end_time=end,
                        title=clip_title,
                        description=clip_desc,
                        reason=str(item.get("reason") or "Engaging moment identified by AI."),
                        score=score,
                    )
                )
            except (TypeError, ValueError):
                continue

    # Rank by score descending and keep non-overlapping clips
    all_candidates.sort(key=lambda c: c.score, reverse=True)
    selected: List[ClipCandidate] = []
    for cand in all_candidates:
        if any(_overlaps(cand, existing) for existing in selected):
            continue
        selected.append(cand)
        if len(selected) >= num_clips:
            break

    # Top up with non-overlapping fallback clips if needed
    if len(selected) < num_clips:
        for fb in _fallback_clips(segments, num_clips, min_duration, max_duration, total_duration):
            if not any(_overlaps(fb, existing) for existing in selected):
                selected.append(fb)
            if len(selected) >= num_clips:
                break

    if not selected:
        return _fallback_clips(segments, num_clips, min_duration, max_duration, total_duration)

    # Order chronologically for a clean viewer experience
    selected.sort(key=lambda c: c.start_time)
    return selected
