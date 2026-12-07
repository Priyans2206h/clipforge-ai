from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional
from faster_whisper import WhisperModel
from app.config import WHISPER_COMPUTE_TYPE, WHISPER_DEVICE, WHISPER_MODEL


@dataclass
class WordTimestamp:
    start: float
    end: float
    word: str


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str
    words: List[WordTimestamp]


_model_instance: Optional[WhisperModel] = None


def get_whisper_model() -> WhisperModel:
    """Lazily load and cache the WhisperModel."""
    global _model_instance
    if _model_instance is None:
        _model_instance = WhisperModel(
            WHISPER_MODEL,
            device=WHISPER_DEVICE,
            compute_type=WHISPER_COMPUTE_TYPE,
        )
    return _model_instance


def transcribe_video(
    video_path: Path,
    total_duration: float = 0.0,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> List[TranscriptSegment]:
    """Transcribe a video file with word-level timestamps."""
    model = get_whisper_model()
    segments_iter, _ = model.transcribe(
        str(video_path),
        word_timestamps=True,
        vad_filter=True,
    )

    last_pct = -1
    results: List[TranscriptSegment] = []
    for seg in segments_iter:
        words: List[WordTimestamp] = []
        if seg.words:
            for w in seg.words:
                cleaned = w.word.strip()
                if cleaned:
                    words.append(WordTimestamp(start=float(w.start), end=float(w.end), word=cleaned))
        results.append(
            TranscriptSegment(
                start=float(seg.start),
                end=float(seg.end),
                text=seg.text.strip(),
                words=words,
            )
        )
        if progress_callback and total_duration > 0:
            pct = min(100, int((float(seg.end) / total_duration) * 100))
            if pct >= last_pct + 2 or pct == 100:
                last_pct = pct
                progress_callback(pct, f"Transcribing audio with Whisper... ({pct}%)")
    return results


def format_transcript_for_llm(segments: List[TranscriptSegment]) -> str:
    """Format timestamped transcript lines for LLM highlight analysis."""
    lines = []
    for seg in segments:
        lines.append(f"[{seg.start:.1f}s - {seg.end:.1f}s] {seg.text}")
    return "\n".join(lines)
