import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable, List, Optional, Tuple


def _ytdlp_base_args() -> List[str]:
    args = ["yt-dlp", "--no-playlist"]
    if shutil.which("node"):
        args.extend(["--js-runtimes", "node"])
    cookies_content = os.getenv("YOUTUBE_COOKIES", "").strip()
    if cookies_content:
        cookies_path = Path("/tmp/yt_cookies.txt")
        cookies_path.write_text(cookies_content, encoding="utf-8")
        args.extend(["--cookies", str(cookies_path)])
    return args


def download_youtube_video(
    url: str,
    output_dir: Path,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> Tuple[Path, str]:
    """Download a YouTube video as MP4 and return (video_path, title)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    base_args = _ytdlp_base_args()

    # First fetch metadata to get the title
    info_cmd = [
        *base_args,
        "--dump-single-json",
        url,
    ]
    info_proc = subprocess.run(info_cmd, capture_output=True, text=True, check=False)
    title = "YouTube Video"
    if info_proc.returncode == 0 and info_proc.stdout.strip():
        try:
            meta = json.loads(info_proc.stdout)
            title = meta.get("title") or title
        except json.JSONDecodeError:
            pass

    output_template = str(output_dir / "source.%(ext)s")
    dl_cmd = [
        *base_args,
        "--newline",
        "-f",
        "bestvideo[height<=720][ext=mp4][protocol^=https]+bestaudio[ext=m4a][protocol^=https]/bestvideo[height<=1080][ext=mp4][protocol^=https]+bestaudio[ext=m4a][protocol^=https]/best[height<=720][ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        output_template,
        url,
    ]
    proc = subprocess.Popen(
        dl_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    last_pct = -1
    tail_lines = []
    if proc.stdout:
        for line in proc.stdout:
            stripped = line.strip()
            if stripped:
                tail_lines.append(stripped)
                if len(tail_lines) > 20:
                    tail_lines.pop(0)
            match = re.search(r"\[download\]\s+(\d+(?:\.\d+)?)%", line)
            if match and progress_callback:
                pct = int(float(match.group(1)))
                if pct != last_pct:
                    last_pct = pct
                    progress_callback(pct, f"Downloading YouTube video... ({pct}%)")

    returncode = proc.wait()
    if returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {' | '.join(tail_lines[-5:])}")

    mp4_path = output_dir / "source.mp4"
    if mp4_path.exists():
        return mp4_path, title

    # Fallback: find whatever file yt-dlp created
    candidates = [p for p in output_dir.iterdir() if p.is_file() and not p.name.endswith(".part")]
    if not candidates:
        raise RuntimeError("yt-dlp completed but no output video file was found.")
    return candidates[0], title
