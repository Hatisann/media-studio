from typing import Any, Literal

from pydantic import BaseModel, Field


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class ProjectInput(BaseModel):
    channel_id: int
    name: str = Field(min_length=1, max_length=160)
    genre: str = Field(min_length=1, max_length=100)
    video_format: str = Field(pattern="^(long|short)$")
    theme: str = Field(default="", max_length=1000)


class ScriptInput(BaseModel):
    content: str = Field(max_length=500000)


class VideoVisualSelection(BaseModel):
    scene_id: int = Field(ge=1, le=6)
    video_id: int | None = Field(default=None, ge=1)


class VisualImageSelection(BaseModel):
    scene_id: int = Field(ge=1, le=6)
    image_title: str | None = Field(default=None, min_length=6, max_length=256)


class VideoExportInput(ScriptInput):
    visual_plan_id: str | None = Field(default=None, min_length=32, max_length=32)
    selected_assets: list[VideoVisualSelection] = Field(default_factory=list, max_length=6)
    selected_images: list[VisualImageSelection] = Field(default_factory=list, max_length=6)
    production_data: dict[str, Any] | None = None


class VideoSceneSearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=120)


class VoiceVoxAudioRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    speaker_id: int = Field(ge=0)
    speed_scale: float = Field(default=1.3, ge=0.5, le=2.0)


class PronunciationRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    speaker_id: int = Field(ge=0)
    use_web_search: bool = False


class PronunciationCorrection(BaseModel):
    original: str = Field(min_length=1, max_length=120)
    replacement: str = Field(min_length=1, max_length=120)
    category: Literal["reading", "number", "particle", "accent", "segmentation", "other"]
    reason: str = Field(min_length=1, max_length=200)


class PronunciationReview(BaseModel):
    changes: list[PronunciationCorrection] = Field(max_length=10)


class SourceInput(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    authors: str = Field(default="", max_length=1000)
    publication_year: int | None = Field(default=None, ge=1000, le=3000)
    doi: str = Field(default="", max_length=300)
    url: str = Field(default="", max_length=2000)
    source_type: str = Field(default="paper", max_length=100)
    notes: str = Field(default="", max_length=5000)


class SourceImport(BaseModel):
    sources: list[SourceInput] = Field(min_length=1)
