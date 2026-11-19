import json

from app.exports.visual_plan import _select_scene_segments, create_visual_plan
from app.providers.wikimedia import CommonsFile, WikimediaError


def _commons_image(title: str = "File:Sleep memory.jpg") -> CommonsFile:
    return CommonsFile(
        title=title,
        page_url="https://commons.wikimedia.org/wiki/File:Sleep_memory.jpg",
        thumbnail_url="https://upload.wikimedia.org/wikipedia/commons/thumb/sleep.jpg",
        license_id="cc-by-sa-4.0",
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        artist="Creator",
        attribution="Creator, CC BY-SA 4.0",
    )


def test_scene_selection_skips_punctuation_only_segments():
    selected = _select_scene_segments("まず説明します。\n最後です！！")

    assert selected == [
        (0, "まず説明します。"),
        (1, "最後です！"),
    ]


def test_scene_selection_skips_comment_call_to_action():
    selected = _select_scene_segments("降水の種類を紹介します。\nぜひコメントで教えてください！")

    assert selected == [(0, "降水の種類を紹介します。")]


def test_visual_plan_uses_hydrogen_once_and_searches_commons_photos():
    class FakeGemini:
        def generate_with_web_search(
            self,
            prompt: str,
            max_tokens: int,
            *,
            web_search: bool,
            response_schema: dict[str, object],
        ) -> dict[str, object]:
            assert web_search is False
            assert max_tokens == 2048
            assert "睡眠中" in prompt
            assert response_schema["properties"]["scenes"]
            assert "image search query in English" in prompt
            return {
                "text": json.dumps(
                    {
                        "scenes": [
                            {
                                "scene_id": 1,
                                "image_query": "sleep memory",
                            }
                        ]
                    },
                    ensure_ascii=False,
                )
            }

    class FakeCommons:
        source = "commons"
        source_name = "Wikimedia Commons"

        def search_images(
            self,
            query: str,
            limit: int,
        ) -> list[CommonsFile]:
            assert query == "sleep memory"
            assert limit == 4
            return [_commons_image()]

    plan = create_visual_plan(
        "記憶は睡眠中に整理されます。", FakeGemini(), FakeCommons()
    )

    assert plan[0]["segment_index"] == 0
    assert plan[0]["image_query"] == "sleep memory"
    assert plan[0]["candidates"][0]["title"] == "File:Sleep memory.jpg"
    assert plan[0]["provider"] == "commons"
    assert plan[0]["search_error"] is None


def test_visual_plan_keeps_other_scenes_when_one_commons_search_fails():
    class FakeGemini:
        def generate_with_web_search(
            self,
            prompt: str,
            max_tokens: int,
            *,
            web_search: bool,
            response_schema: dict[str, object],
        ) -> dict[str, object]:
            assert prompt and max_tokens == 2048 and web_search is False
            assert response_schema["properties"]["scenes"]
            return {
                "text": json.dumps(
                    {
                        "scenes": [
                            {"scene_id": 1, "image_query": "sleep memory"},
                            {"scene_id": 2, "image_query": "rain drops"},
                        ]
                    },
                    ensure_ascii=False,
                )
            }

    class FakeCommons:
        source = "commons"
        source_name = "Wikimedia Commons"

        def search_images(
            self,
            query: str,
            limit: int,
        ) -> list[CommonsFile]:
            if query == "sleep memory":
                raise WikimediaError("Commons temporarily unavailable")
            assert limit == 4
            return [_commons_image("File:Rain.jpg")]

    plan = create_visual_plan(
        "記憶は睡眠中に整理されます。\n雨粒が窓を流れます。",
        FakeGemini(),
        FakeCommons(),
    )
    assert plan[0]["candidates"] == []
    assert plan[0]["search_error"] == "Commons temporarily unavailable"
    assert plan[1]["candidates"][0]["title"] == "File:Rain.jpg"
