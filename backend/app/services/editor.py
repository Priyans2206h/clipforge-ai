import json
import shutil
import subprocess
from pathlib import Path
from typing import List

from app.models import AspectRatio, CaptionPosition, CaptionStyle
from app.services.transcriber import TranscriptSegment, WordTimestamp


def _resolve_bin(name: str) -> str:
    full_path = Path(f"/opt/homebrew/opt/ffmpeg-full/bin/{name}")
    if full_path.exists():
        return str(full_path)
    return shutil.which(name) or name


def get_video_duration(video_path: Path) -> float:
    """Return video duration in seconds via ffprobe."""
    cmd = [
        _resolve_bin("ffprobe"),
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)
    return float(data["format"]["duration"])


def _hex_to_ass_color(hex_color: str) -> str:
    """Convert #RRGGBB to ASS &H00BBGGRR format."""
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        cleaned = "FACC15"
    r, g, b = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H00{b.upper()}{g.upper()}{r.upper()}"


def _format_ass_time(seconds: float) -> str:
    """Format seconds as H:MM:SS.cs for ASS subtitles."""
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hrs}:{mins:02d}:{secs:05.2f}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _collect_words_in_range(
    segments: List[TranscriptSegment], start_time: float, end_time: float
) -> List[WordTimestamp]:
    words: List[WordTimestamp] = []
    for seg in segments:
        if seg.end < start_time or seg.start > end_time:
            continue
        if seg.words:
            for w in seg.words:
                if w.end >= start_time and w.start <= end_time:
                    words.append(
                        WordTimestamp(
                            start=max(0.0, w.start - start_time),
                            end=max(0.0, w.end - start_time),
                            word=w.word,
                        )
                    )
        else:
            # Fallback if word timestamps weren't present
            tokens = seg.text.split()
            if not tokens:
                continue
            seg_start = max(0.0, seg.start - start_time)
            seg_end = max(seg_start + 0.1, min(end_time, seg.end) - start_time)
            step = (seg_end - seg_start) / len(tokens)
            for idx, tok in enumerate(tokens):
                words.append(
                    WordTimestamp(
                        start=seg_start + idx * step,
                        end=seg_start + (idx + 1) * step,
                        word=tok,
                    )
                )
    return words


def generate_ass_subtitles(
    segments: List[TranscriptSegment],
    start_time: float,
    end_time: float,
    output_ass_path: Path,
    aspect_ratio: AspectRatio,
    caption_style: CaptionStyle,
    caption_color: str,
    caption_position: CaptionPosition,
) -> None:
    """Generate an ASS subtitle file styled for the chosen caption mode."""
    play_res_x, play_res_y = (1080, 1920) if aspect_ratio == AspectRatio.VERTICAL else (1920, 1080)

    if caption_position == CaptionPosition.TOP:
        alignment = 8
        margin_v = 160 if aspect_ratio == AspectRatio.VERTICAL else 70
    elif caption_position == CaptionPosition.CENTER:
        alignment = 5
        margin_v = 0
    else:
        alignment = 2
        margin_v = 260 if aspect_ratio == AspectRatio.VERTICAL else 80

    highlight_ass = _hex_to_ass_color(caption_color)
    white_ass = "&H00FFFFFF"
    black_ass = "&H00000000"
    box_back = "&H80000000"

    if caption_style == CaptionStyle.CLASSIC:
        font_size = 54 if aspect_ratio == AspectRatio.VERTICAL else 48
        style_line = (
            f"Style: Default,Arial,{font_size},{white_ass},{white_ass},{black_ass},{box_back},"
            f"-1,0,0,0,100,100,0,0,3,2,0,{alignment},40,40,{margin_v},1"
        )
    elif caption_style == CaptionStyle.BOLD_POP:
        font_size = 76 if aspect_ratio == AspectRatio.VERTICAL else 64
        style_line = (
            f"Style: Default,Arial,{font_size},{highlight_ass},{white_ass},{black_ass},{black_ass},"
            f"-1,0,0,0,100,100,0,0,1,5,3,{alignment},50,50,{margin_v},1"
        )
    else:
        # WORD_HIGHLIGHT
        font_size = 70 if aspect_ratio == AspectRatio.VERTICAL else 60
        style_line = (
            f"Style: Default,Arial,{font_size},{white_ass},{highlight_ass},{black_ass},{black_ass},"
            f"-1,0,0,0,100,100,0,0,1,4,2,{alignment},50,50,{margin_v},1"
        )

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{style_line}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    words = _collect_words_in_range(segments, start_time, end_time)
    events: List[str] = []

    if caption_style == CaptionStyle.WORD_HIGHLIGHT:
        # Group 4 words per phrase, highlight each active word in turn
        chunk_size = 4
        for i in range(0, len(words), chunk_size):
            chunk = words[i : i + chunk_size]
            for active_idx, active_word in enumerate(chunk):
                w_start = _format_ass_time(active_word.start)
                w_end = _format_ass_time(max(active_word.end, active_word.start + 0.08))
                parts = []
                for idx, w in enumerate(chunk):
                    esc = _escape_ass_text(w.word.upper())
                    if idx == active_idx:
                        parts.append(f"{{\\c{highlight_ass}\\fscx112\\fscy112}}{esc}{{\\c{white_ass}\\fscx100\\fscy100}}")
                    else:
                        parts.append(esc)
                events.append(f"Dialogue: 0,{w_start},{w_end},Default,,0,0,0,,{' '.join(parts)}")

    elif caption_style == CaptionStyle.BOLD_POP:
        # 2-3 punchy uppercase words at a time
        chunk_size = 3
        for i in range(0, len(words), chunk_size):
            chunk = words[i : i + chunk_size]
            c_start = _format_ass_time(chunk[0].start)
            c_end = _format_ass_time(max(chunk[-1].end, chunk[0].start + 0.15))
            text = _escape_ass_text(" ".join(w.word.upper() for w in chunk))
            events.append(f"Dialogue: 0,{c_start},{c_end},Default,,0,0,0,,{text}")

    elif caption_style == CaptionStyle.CLASSIC:
        # 6-8 words per subtitle line
        chunk_size = 7
        for i in range(0, len(words), chunk_size):
            chunk = words[i : i + chunk_size]
            c_start = _format_ass_time(chunk[0].start)
            c_end = _format_ass_time(max(chunk[-1].end, chunk[0].start + 0.2))
            text = _escape_ass_text(" ".join(w.word for w in chunk))
            events.append(f"Dialogue: 0,{c_start},{c_end},Default,,0,0,0,,{text}")

    output_ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def render_clip(
    source_video: Path,
    output_video: Path,
    start_time: float,
    end_time: float,
    aspect_ratio: AspectRatio,
    caption_style: CaptionStyle,
    caption_color: str,
    caption_position: CaptionPosition,
    segments: List[TranscriptSegment],
) -> None:
    """Cut, crop/scale, and burn captions into an output MP4 clip."""
    output_video.parent.mkdir(parents=True, exist_ok=True)
    duration = max(1.0, end_time - start_time)

    ass_path = output_video.with_suffix(".ass")
    ass_filter = ""
    if caption_style != CaptionStyle.NONE:
        generate_ass_subtitles(
            segments=segments,
            start_time=start_time,
            end_time=end_time,
            output_ass_path=ass_path,
            aspect_ratio=aspect_ratio,
            caption_style=caption_style,
            caption_color=caption_color,
            caption_position=caption_position,
        )
        # Escape path for ffmpeg ass filter
        escaped_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
        ass_filter = f"ass='{escaped_ass}'"

    if aspect_ratio == AspectRatio.VERTICAL:
        # Fit the complete source video inside 1080x1920 (9:16) over a blurred background fill
        # so nothing on the left/right of a 16:9 video is cropped out.
        fg_chain = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,setsar=1,gblur=sigma=25,eq=brightness=-0.12[bg_blur];"
            "[fg]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg_scaled];"
            "[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2"
        )
        if ass_filter:
            filter_complex = f"{fg_chain},{ass_filter}[vout]"
        else:
            filter_complex = f"{fg_chain}[vout]"

        filter_args = [
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "0:a?",
        ]
    else:
        # Scale/pad cleanly to 1920x1080 16:9
        vf_parts = [
            "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos",
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
            "setsar=1",
        ]
        if ass_filter:
            vf_parts.append(ass_filter)
        filter_args = ["-vf", ",".join(vf_parts)]

    cmd = [
        _resolve_bin("ffmpeg"),
        "-y",
        "-ss",
        f"{start_time:.2f}",
        "-i",
        str(source_video),
        "-t",
        f"{duration:.2f}",
        *filter_args,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(output_video),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {proc.stderr[-1000:]}")
