from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class AspectRatio(str, Enum):
    VERTICAL = "9:16"
    HORIZONTAL = "16:9"


class CaptionStyle(str, Enum):
    WORD_HIGHLIGHT = "word_highlight"
    CLASSIC = "classic"
    BOLD_POP = "bold_pop"
    NONE = "none"


class CaptionPosition(str, Enum):
    BOTTOM = "bottom"
    CENTER = "center"
    TOP = "top"


class JobStatus(str, Enum):
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    TRANSCRIBING = "transcribing"
    ANALYZING = "analyzing"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"


class ClipOptions(BaseModel):
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL
    caption_style: CaptionStyle = CaptionStyle.WORD_HIGHLIGHT
    caption_color: str = Field(default="#FACC15", description="Highlight or primary caption hex color")
    caption_position: CaptionPosition = CaptionPosition.BOTTOM
    min_duration: int = Field(default=20, ge=5, le=180)
    max_duration: int = Field(default=60, ge=10, le=300)
    num_clips: int = Field(default=3, ge=1, le=10)
    llm_model: Optional[str] = None


class CreateJobRequest(BaseModel):
    youtube_url: Optional[str] = None
    uploaded_file_path: Optional[str] = None
    options: ClipOptions = Field(default_factory=ClipOptions)


class GeneratedClip(BaseModel):
    id: str
    title: str
    description: str = ""
    reason: str
    start_time: float
    end_time: float
    duration: float
    aspect_ratio: AspectRatio
    caption_style: CaptionStyle
    file_url: str
    filename: str


class JobRecord(BaseModel):
    id: str
    status: JobStatus
    progress: int = 0
    message: str = "Queued"
    source_title: Optional[str] = None
    youtube_url: Optional[str] = None
    options: ClipOptions
    clips: List[GeneratedClip] = Field(default_factory=list)
    error: Optional[str] = None
    created_at: str
    updated_at: str
