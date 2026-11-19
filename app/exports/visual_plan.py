import json
import unicodedata
from collections.abc import Mapping
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from app.exports.ymm4 import script_segments
from app.providers.stock_video import VideoProviderError
from app.providers.wikimedia import CommonsFile


MAX_VISUAL_SCENES = 6
MAX_SCENE_TEXT = 320
CALL_TO_ACTIONS = (
    "コメントで教えて",
    "ぜひコメント",
    "コメント欄",
    "チャンネル登録",
    "高評価",
    "ご視聴ありがとう",
)


class VisualPlanGeminiProvider(Protocol):
    def generate_with_web_search(
        self,
        prompt: str,
        max_tokens: int,
        *,
        web_search: bool,
        response_schema: dict[str, object],
    ) -> Mapping[str, object]: ...


class VideoSearchProvider(Protocol):
    source: str
    source_name: str

    def search_images(
        self,
        query: str,
        limit: int,
    ) -> list[CommonsFile]: ...


class VisualSuggestion(BaseModel):
    scene_id: int = Field(ge=1, le=MAX_VISUAL_SCENES)
    image_query: str = Field(min_length=2, max_length=120)


class VisualSuggestionResponse(BaseModel):
    scenes: list[VisualSuggestion] = Field(min_length=1, max_length=MAX_VISUAL_SCENES)


def _select_scene_segments(content: str) -> list[tuple[int, str]]:
    segments = script_segments(content.replace("**", ""))
    eligible_segments = [
        (index, segment)
        for index, segment in enumerate(segments)
        if any(unicodedata.category(character)[0] in {"L", "N"} for character in segment)
        and not any(marker in segment for marker in CALL_TO_ACTIONS)
    ]
    if not eligible_segments:
        raise ValueError("台本に場面候補として使える文章がありません")
    if len(eligible_segments) <= MAX_VISUAL_SCENES:
        indices = list(range(len(eligible_segments)))
    else:
        indices = [
            round(index * (len(eligible_segments) - 1) / (MAX_VISUAL_SCENES - 1))
            for index in range(MAX_VISUAL_SCENES)
        ]
    return [eligible_segments[index] for index in indices]


def create_visual_plan(
    content: str,
    gemini: VisualPlanGeminiProvider,
    video_provider: VideoSearchProvider,
) -> list[dict[str, object]]:
    selected_segments = _select_scene_segments(content)
    prompt_scenes = [
        {
            "scene_id": scene_id,
            "script_excerpt": segment[:MAX_SCENE_TEXT],
        }
        for scene_id, (_, segment) in enumerate(selected_segments, start=1)
    ]
    prompt = (
        "You are selecting Wikimedia Commons photo search terms for a Japanese educational video. "
        "For each supplied scene, return one concise image search query in English. "
        "Name a concrete, photographable subject from the excerpt; prefer the exact phenomenon, "
        "object, place, or person over generic mood words. Use 2 to 5 concrete keywords. "
        "Do not invent facts, add text overlays, or rewrite the narration. "
        "For rhetorical questions or calls to comment/subscribe, search for the subject being discussed. "
        "Return exactly one result per scene_id and no other fields.\n"
        f"Input: {json.dumps({'scenes': prompt_scenes}, ensure_ascii=False)}"
    )
    try:
        result = gemini.generate_with_web_search(
            prompt,
            max_tokens=2048,
            web_search=False,
            response_schema=VisualSuggestionResponse.model_json_schema(mode="validation"),
        )
        response_text = result.get("text")
        if not isinstance(response_text, str):
            raise RuntimeError("Geminiの場面候補にテキスト応答がありません")
        suggestion_response = VisualSuggestionResponse.model_validate(json.loads(response_text))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise RuntimeError("Geminiの場面候補を検証できませんでした。再度候補を作成してください") from exc

    expected_ids = set(range(1, len(selected_segments) + 1))
    suggestions = {item.scene_id: item for item in suggestion_response.scenes}
    if set(suggestions) != expected_ids:
        raise RuntimeError("Geminiの場面候補が不足または重複しています。再度候補を作成してください")

    plan: list[dict[str, object]] = []
    for scene_id, (segment_index, segment) in enumerate(selected_segments, start=1):
        suggestion = suggestions[scene_id]
        excerpt = segment[:MAX_SCENE_TEXT]
        image_query = suggestion.image_query.strip()
        if len(image_query) < 2:
            raise RuntimeError(
                f"Geminiの写真検索語が空です（場面 {scene_id}）。再度候補を作成してください"
            )
        search_error = None
        try:
            candidates = video_provider.search_images(image_query, limit=4)
        except VideoProviderError as exc:
            candidates = []
            search_error = str(exc)
        plan.append(
            {
                "scene_id": scene_id,
                "segment_index": segment_index,
                "source_excerpt": excerpt,
                "image_query": image_query,
                "candidates": [candidate.as_dict() for candidate in candidates],
                "provider": getattr(video_provider, "source", "pexels"),
                "provider_name": getattr(video_provider, "source_name", "Pexels"),
                "search_error": search_error,
            }
        )
    return plan
