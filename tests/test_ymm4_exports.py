import io
import json
import wave
import zipfile

from fastapi.testclient import TestClient

from app import main
from app.database import initialize_database
from app.exports import video
from app.exports.ymm4 import (
    NURSE_ROBO_NAME,
    build_experimental_ymmp,
    build_script_text,
    build_ymm4_package,
    script_segments_with_expressions,
    strip_nonspoken_markers,
)
from app.providers.wikimedia import CommonsFile


def test_video_provider_falls_back_to_keyless_commons(monkeypatch):
    monkeypatch.setattr(main.settings, "pexels_api_key", "")
    assert main._create_video_provider().source == "commons"

    monkeypatch.setattr(main.settings, "pexels_api_key", "optional-key")
    assert main._create_video_provider().source == "pexels"


def test_visual_plan_uses_commons_photos_and_exports_selected_image(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "database_path", tmp_path / "studio.db")
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main.settings, "gemini_model", "gemini-4-hydrogen")
    monkeypatch.setattr(main.settings, "pexels_api_key", "")
    initialize_database(tmp_path / "studio.db")
    asset = CommonsFile(
        title="File:Example photo.jpg",
        page_url="https://commons.wikimedia.org/wiki/File:Example_photo.jpg",
        thumbnail_url="https://upload.wikimedia.org/wikipedia/commons/thumb/example.jpg",
        license_id="cc-by-sa-4.0",
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        artist="Creator",
        attribution="Creator, CC BY-SA 4.0",
    )

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            assert api_key == "test-key"

        def generate_with_web_search(
            self, prompt, max_tokens, *, web_search, response_schema
        ):
            return {
                "text": json.dumps(
                    {"scenes": [{"scene_id": 1, "image_query": "sleep memory"}]}
                )
            }

    class FakeWikimediaProvider:
        source = "commons"
        source_name = "Wikimedia Commons"

        def __init__(self, timeout_seconds):
            assert timeout_seconds > 0

        def search_images(self, query, limit):
            assert query == "sleep memory"
            assert limit == 4
            return [asset]

        def get_file(self, title):
            assert title == asset.title
            return asset

        def download_image(self, image, destination):
            assert image.title == asset.title
            destination.parent.mkdir(parents=True, exist_ok=True)
            from PIL import Image

            Image.new("RGB", (4, 4), "blue").save(destination, format="JPEG")

    def fake_render_video(
        content, audio_path, title, video_format, output_path, visual_scenes=None,
        character_path=None, character_assets=None,
    ):
        assert content == "記憶は睡眠中に整理されます。"
        assert audio_path.is_file()
        assert video_format == "long"
        assert visual_scenes[0].image_path.is_file()
        assert visual_scenes[0].attribution["license_name"] == "CC BY-SA 4.0"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"commons mp4")

    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    monkeypatch.setattr(main, "WikimediaProvider", FakeWikimediaProvider)
    monkeypatch.setattr(main, "render_video", fake_render_video)

    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Commons export",
                "genre": "解説",
                "video_format": "long",
                "theme": "動画素材",
            },
        ).json()
        audio = client.post(
            f"/api/projects/{project['id']}/audio",
            files={"file": ("voice.wav", make_wav(), "audio/wav")},
        ).json()
        response = client.post(
            f"/api/projects/{project['id']}/visual-plan",
            json={"content": "記憶は睡眠中に整理されます。"},
        )
        plan = response.json()
        exported = client.post(
            f"/api/projects/{project['id']}/export/video?audio_id={audio['id']}",
            json={
                "content": "記憶は睡眠中に整理されます。",
                "visual_plan_id": plan["id"],
                "selected_images": [{"scene_id": 1, "image_title": asset.title}],
            },
        )
        listing = client.get(f"/api/projects/{project['id']}/videos").json()

    assert response.status_code == 201
    result = plan
    assert result["provider_name"] == "Wikimedia Commons"
    assert result["scenes"][0]["candidates"][0]["title"] == asset.title
    assert exported.status_code == 201
    assert listing[0]["sources"][0]["license_name"] == "CC BY-SA 4.0"


def test_legacy_video_plan_migrates_to_photos_without_calling_gemini(tmp_path, monkeypatch):
    database_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", database_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(database_path)
    photo = CommonsFile(
        title="File:Graupel.jpg",
        page_url="https://commons.wikimedia.org/wiki/File:Graupel.jpg",
        thumbnail_url="https://thumb.wikimedia.org/example.jpg",
        license_id="cc-by-sa-4.0",
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        artist="Creator",
        attribution="Creator, CC BY-SA 4.0",
    )

    class UnexpectedGeminiProvider:
        def __init__(self, *args, **kwargs):
            raise AssertionError("Existing scripts should reuse their saved search query")

    class FakeWikimediaProvider:
        source = "commons"
        source_name = "Wikimedia Commons"

        def __init__(self, timeout_seconds):
            pass

        def search_images(self, query, limit):
            assert query == "graupel snow pellets"
            assert limit == 4
            return [photo]

    monkeypatch.setattr(main, "GeminiProvider", UnexpectedGeminiProvider)
    monkeypatch.setattr(main, "WikimediaProvider", FakeWikimediaProvider)

    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Legacy plan",
                "genre": "気象",
                "video_format": "long",
                "theme": "",
            },
        ).json()
        script = "雪霰が降りました。"
        plan_id = "a" * 32
        with main.get_connection() as db:
            db.execute(
                """INSERT INTO video_visual_plans(id,project_id,script_hash,plan_json)
                VALUES(?,?,?,?)""",
                (
                    plan_id,
                    project["id"],
                    main.hashlib.sha256(script.encode()).hexdigest(),
                    json.dumps(
                        {
                            "version": 2,
                            "model": "gemini-4-hydrogen",
                            "orientation": "landscape",
                            "scenes": [
                                {
                                    "scene_id": 1,
                                    "segment_index": 0,
                                    "source_excerpt": script,
                                    "video_query": "graupel snow pellets",
                                    "candidates": [],
                                }
                            ],
                        }
                    ),
                ),
            )
            db.commit()

        response = client.post(
            f"/api/projects/{project['id']}/visual-plan",
            json={"content": script},
        )

    assert response.status_code == 201
    assert response.json()["cached"] is True
    assert response.json()["scenes"][0]["candidates"][0]["title"] == photo.title


def test_character_image_upload_normalizes_and_can_be_removed(tmp_path, monkeypatch):
    from PIL import Image

    database_path = tmp_path / "studio.db"
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(main.settings, "database_path", database_path)
    monkeypatch.setattr(main.settings, "upload_dir", upload_dir)
    initialize_database(database_path)
    image_buffer = io.BytesIO()
    Image.new("RGBA", (4, 8), (255, 0, 0, 128)).save(image_buffer, format="PNG")

    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Character upload",
                "genre": "解説",
                "video_format": "short",
                "theme": "",
            },
        ).json()
        project_id = project["id"]
        upload = client.post(
            f"/api/projects/{project_id}/character-image",
            files={"file": ("character.png", image_buffer.getvalue(), "image/png")},
        )
        stored = client.get(f"/api/projects/{project_id}/character-image")
        remove = client.delete(f"/api/projects/{project_id}/character-image")

    assert upload.status_code == 201
    assert stored.status_code == 200
    with Image.open(io.BytesIO(stored.content)) as loaded:
        assert loaded.mode == "RGBA"
        assert loaded.size == (4, 8)
    assert remove.status_code == 204


def test_expression_directives_are_nonspoken_and_follow_segments():
    content = "[[表情:通常]]こんにちは。[[表情:笑顔]]うれしいですね。"

    assert script_segments_with_expressions(content) == [
        ("こんにちは。", "通常"),
        ("うれしいですね。", "笑顔"),
    ]
    assert strip_nonspoken_markers(content) == "こんにちは。うれしいですね。"
    assert "[[表情:" not in build_script_text(content)


def test_video_renderer_selects_character_image_for_each_expression(tmp_path, monkeypatch):
    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(make_wav())
    bgm_path = tmp_path / "FutureJuice.mp3"
    bgm_path.write_bytes(b"test-bgm")
    normal = tmp_path / "normal.png"
    smile = tmp_path / "smile.png"
    rendered_characters = []
    ffmpeg_args = []

    def fake_render_card(*args, **kwargs):
        rendered_characters.append(args[-1])
        args[0].write_bytes(b"frame")

    def fake_run(args, **kwargs):
        from types import SimpleNamespace

        from pathlib import Path

        ffmpeg_args.extend(args)
        Path(args[-1]).write_bytes(b"mp4")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(video.shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(video, "_resolve_bgm_path", lambda: bgm_path)
    monkeypatch.setattr(video, "_render_card", fake_render_card)
    monkeypatch.setattr(video.subprocess, "run", fake_run)

    video.render_video(
        "[[表情:通常]]こんにちは。[[表情:笑顔]]うれしいですね。",
        audio_path,
        "テスト",
        "short",
        tmp_path / "output.mp4",
        character_assets={"通常": normal, "笑顔": smile},
    )

    assert rendered_characters == [normal, smile]
    assert str(bgm_path) in ffmpeg_args
    audio_filter = ffmpeg_args[ffmpeg_args.index("-filter_complex") + 1]
    assert "amix=inputs=2" in audio_filter
    assert "mod(t\\,104.220708)" in audio_filter


def test_video_renderer_mixes_bgm_when_visual_clips_are_used(tmp_path, monkeypatch):
    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(make_wav())
    clip_path = tmp_path / "clip.mp4"
    clip_path.write_bytes(b"clip")
    bgm_path = tmp_path / "FutureJuice.mp3"
    bgm_path.write_bytes(b"test-bgm")
    ffmpeg_args = []

    def fake_render_overlay(path, *args, **kwargs):
        path.write_bytes(b"overlay")

    def fake_run(args, **kwargs):
        from types import SimpleNamespace

        from pathlib import Path

        ffmpeg_args.extend(args)
        Path(args[-1]).write_bytes(b"mp4")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(video.shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(video, "_resolve_bgm_path", lambda: bgm_path)
    monkeypatch.setattr(video, "_render_video_overlay", fake_render_overlay)
    monkeypatch.setattr(video.subprocess, "run", fake_run)

    video.render_video(
        "こんにちは。",
        audio_path,
        "テスト",
        "long",
        tmp_path / "output.mp4",
        visual_scenes={0: video.VisualCue(None, (), video_path=clip_path)},
    )

    assert str(bgm_path) in ffmpeg_args
    audio_filter = ffmpeg_args[ffmpeg_args.index("-filter_complex") + 1]
    assert "[2:a:0][bgm]amix=inputs=2" in audio_filter


def test_short_layout_uses_top_caption_and_paper_canvas(tmp_path):
    from PIL import Image

    frame = tmp_path / "short.png"
    video._render_card(
        frame,
        "テスト",
        "合理的な選択",
        0,
        1,
        1080,
        1920,
        video_format="short",
    )

    with Image.open(frame) as rendered:
        assert rendered.size == (1080, 1920)
        assert max(rendered.getpixel((0, 360))) < 20
        assert min(rendered.getpixel((540, 760))) > 200


def test_long_layout_uses_navy_background_and_bottom_subtitle_band(tmp_path):
    from PIL import Image

    frame = tmp_path / "long.png"
    video._render_card(
        frame,
        "章タイトル",
        "ところが実際は違います。",
        0,
        1,
        1920,
        1080,
        video_format="long",
    )

    with Image.open(frame) as rendered:
        assert rendered.size == (1920, 1080)
        assert rendered.getpixel((1910, 540))[2] > 30
        assert max(rendered.getpixel((10, 1070))) < 20


def test_short_caption_segments_are_limited_to_twelve_characters():
    captions = video._short_caption_segments("これは**とても長い**テロップの分割テストです。")

    assert captions
    assert all(len(caption) <= 12 for caption in captions)
    assert all("**" not in caption for caption in captions)


def test_production_data_drives_captions_durations_and_chapter_badges():
    short_data = {
        "beats": [
            {
                "timecode": "00:00-00:04",
                "narration": "最初の説明。",
                "caption": "最初の字幕",
                "visual_direction": "人物から矢印を右へ伸ばす。",
                "animation": "矢印を右へ移動。",
                "sound_effect": "なし",
            },
            {
                "timecode": "00:04-00:08",
                "narration": "次の説明。",
                "caption": "次の字幕",
                "visual_direction": "数値を強調する。",
                "animation": "数値をポップイン。",
                "sound_effect": "なし",
            },
        ]
    }

    captions, cues, durations = video._build_production_captions(
        "short", short_data, expected_segment_count=2, audio_duration=10
    )

    assert captions == [("最初の字幕", 0), ("次の字幕", 1)]
    assert [cue.visual_direction for cue in cues] == [
        "人物から矢印を右へ伸ばす。",
        "数値を強調する。",
    ]
    assert durations == [5, 5]

    long_data = {
        "opening": [
            {
                "timecode": "00:00-00:03",
                "narration": "導入です。",
                "caption": "導入字幕",
                "slide_direction": "導入スライド。",
                "sound_effect": "なし",
            }
        ],
        "chapters": [
            {
                "title": "第一章",
                "eye_catch": "黒背景タイトル。",
                "beats": [
                    {
                        "timecode": "00:03-00:06",
                        "narration": "本編です。",
                        "caption": "本編字幕",
                        "slide_direction": "比較図。",
                        "sound_effect": "なし",
                    }
                ],
            }
        ],
        "ending": [
            {
                "timecode": "00:06-00:09",
                "narration": "まとめです。",
                "caption": "まとめ字幕",
                "slide_direction": "まとめ図。",
                "sound_effect": "なし",
            }
        ],
    }
    _, long_cues, long_durations = video._build_production_captions(
        "long", long_data, expected_segment_count=3, audio_duration=9
    )

    assert [cue.chapter_title for cue in long_cues] == ["導入", "第一章", "まとめ"]
    assert long_cues[1].chapter_eye_catch == "黒背景タイトル。"
    assert long_durations == [3, 3, 3]


def test_character_asset_library_replaces_and_serves_images(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(main.settings, "database_path", tmp_path / "studio.db")
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(tmp_path / "studio.db")

    def png(color):
        image_buffer = io.BytesIO()
        Image.new("RGBA", (4, 8), color).save(image_buffer, format="PNG")
        return image_buffer.getvalue()

    with TestClient(main.app) as client:
        first = client.post(
            "/api/character-assets",
            data={"expression": "笑顔"},
            files={"file": ("smile.png", png((255, 0, 0, 255)), "image/png")},
        )
        replaced = client.post(
            "/api/character-assets",
            data={"expression": "笑顔"},
            files={"file": ("smile-new.png", png((0, 255, 0, 255)), "image/png")},
        )
        listing = client.get("/api/character-assets")
        stored = client.get(replaced.json()["image_url"])
        removed = client.delete(f"/api/character-assets/{replaced.json()['id']}")

    assert first.status_code == 201
    assert replaced.status_code == 201
    assert len(listing.json()) == 1
    assert listing.json()[0]["original_filename"] == "smile-new.png"
    with Image.open(io.BytesIO(stored.content)) as loaded:
        assert loaded.getpixel((0, 0)) == (0, 255, 0, 255)
    assert removed.status_code == 204


def test_script_prompt_uses_only_registered_expression_names(tmp_path, monkeypatch):
    database_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", database_path)
    initialize_database(database_path)

    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Expression prompt",
                "genre": "解説",
                "video_format": "long",
                "theme": "表情タグ",
            },
        ).json()

    draft_project, sources = main.get_script_draft_context(project["id"])
    prompt = main.build_script_prompt(draft_project, sources, ["通常", "笑顔"])

    assert "[[表情:表情名]]" in prompt
    assert "「通常、笑顔」" in prompt
    assert "一覧にない表情名は作らない" in prompt


def test_video_font_uses_installed_linux_noto_font(monkeypatch):
    noto_font = video.Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    selected = {}
    font = object()
    monkeypatch.setattr(
        video.Path,
        "is_file",
        lambda path: path == noto_font,
    )
    monkeypatch.setattr(
        video.ImageFont,
        "truetype",
        lambda path, size: selected.update(path=path, size=size) or font,
    )

    assert video._font(28) is font
    assert selected == {"path": str(noto_font), "size": 28}


def test_video_font_prefers_custom_font_for_style(monkeypatch):
    custom_font = video.Path("MPLUSRounded1c-Black.ttf")
    selected = {}
    font = object()
    monkeypatch.setitem(video.CUSTOM_FONT_PATHS, "short", custom_font)
    monkeypatch.setattr(video.Path, "is_file", lambda path: path == custom_font)
    monkeypatch.setattr(
        video.ImageFont,
        "truetype",
        lambda path, size: selected.update(path=path, size=size) or font,
    )

    assert video._font(48, "short") is font
    assert selected == {"path": str(custom_font), "size": 48}


def make_wav(seconds: int = 3) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * (24000 * seconds))
    return buffer.getvalue()


def make_project_template() -> bytes:
    project = {
        "Timeline": {
            "Items": [
                {
                    "$type": "YukkuriMovieMaker.Project.Items.VoiceItem, YukkuriMovieMaker",
                    "Serif": "テンプレート",
                    "Hatsuon": "てんぷれーと",
                    "Frame": 5,
                    "Length": 90,
                    "CharacterName": NURSE_ROBO_NAME,
                    "VoiceLength": "00:00:1.5",
                    "VoiceCache": "cached",
                },
                {"$type": "YukkuriMovieMaker.Project.Items.ImageItem, YukkuriMovieMaker"},
            ]
        }
    }
    return json.dumps(project, ensure_ascii=False).encode("utf-8")


def test_ymm4_package_contains_import_files_and_approximate_subtitles():
    package = build_ymm4_package("最初の文。次の文！", make_wav())

    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        assert set(archive.namelist()) == {
            "ymm4_script.txt",
            "subtitles.srt",
            "voice.wav",
            "README.txt",
        }
        script = archive.read("ymm4_script.txt").decode("utf-8-sig")
        subtitles = archive.read("subtitles.srt").decode("utf-8-sig")
        readme = archive.read("README.txt").decode("utf-8-sig")

    assert script.splitlines() == [
        f'{NURSE_ROBO_NAME}「最初の文。」',
        f'{NURSE_ROBO_NAME}「次の文！」',
    ]
    assert "00:00:00,000 -->" in subtitles
    assert "00:00:03,000" in subtitles
    assert "概算" in readme


def test_build_script_text_escapes_yukkuri_script_quotes():
    assert build_script_text("「引用」") == f'{NURSE_ROBO_NAME}「\\「引用\\」」\n'


def test_srt_timestamps_stay_within_short_audio_duration():
    package = build_ymm4_package("あ" * 100 + "。い。う。", make_wav(seconds=1))
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        subtitles = archive.read("subtitles.srt").decode("utf-8-sig")

    assert subtitles.strip().splitlines()[-2].endswith("00:00:01,000")


def test_experimental_ymmp_replaces_voice_items_and_preserves_other_items():
    generated = build_experimental_ymmp(make_project_template(), "一つ目。二つ目。")
    project = json.loads(generated.decode("utf-8-sig"))
    items = project["Timeline"]["Items"]

    assert [item["Serif"] for item in items[:2]] == ["一つ目。", "二つ目。"]
    assert items[0]["Frame"] == 0
    assert items[0]["VoiceCache"] == ""
    assert items[0]["Hatsuon"] == "一つ目。"
    assert items[1]["Frame"] == items[0]["Length"]
    assert items[2]["$type"].endswith("ImageItem, YukkuriMovieMaker")


def test_experimental_ymmp_requires_a_voice_item_template():
    template = json.dumps({"Timeline": {"Items": []}}).encode()

    try:
        build_experimental_ymmp(template, "テスト。")
    except ValueError as exc:
        assert "音声アイテムがありません" in str(exc)
    else:
        raise AssertionError("A template without a voice item must be rejected")


def test_ymm4_export_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "database_path", tmp_path / "studio.db")
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(tmp_path / "studio.db")

    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "YMM4 export",
                "genre": "解説",
                "video_format": "short",
                "theme": "字幕出力",
            },
        ).json()
        project_id = project["id"]
        missing_audio = client.post(
            f"/api/projects/{project_id}/export/ymm4?audio_id=1",
            json={"content": "テスト。"},
        )
        assert missing_audio.status_code == 404

        audio = client.post(
            f"/api/projects/{project_id}/audio",
            files={"file": ("voice.wav", make_wav(), "audio/wav")},
        ).json()
        package_response = client.post(
            f"/api/projects/{project_id}/export/ymm4?audio_id={audio['id']}",
            json={"content": "音声に合わせる字幕。"},
        )
        assert package_response.status_code == 200
        assert package_response.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(package_response.content)) as archive:
            assert "voice.wav" in archive.namelist()
            assert "音声に合わせる字幕。" in archive.read(
                "subtitles.srt"
            ).decode("utf-8-sig")

        project_response = client.post(
            f"/api/projects/{project_id}/export/ymm4/experimental",
            data={"content": "出力テスト。"},
            files={
                "template": (
                    "template.ymmp",
                    make_project_template(),
                    "application/json",
                )
            },
        )
        assert project_response.status_code == 200
        assert project_response.headers["content-disposition"].endswith(
            'filename="ymm4_experimental.ymmp"'
        )
        generated = json.loads(project_response.content.decode("utf-8-sig"))
        assert generated["Timeline"]["Items"][0]["Serif"] == "出力テスト。"


def test_video_export_saves_and_serves_mp4(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "database_path", tmp_path / "studio.db")
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(tmp_path / "studio.db")

    def fake_render_video(
        content, audio_path, title, video_format, output_path, character_path=None,
        character_assets=None,
    ):
        assert content == "自動生成の字幕。"
        assert audio_path.is_file()
        assert title == "動画 export"
        assert video_format == "short"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"test mp4")

    monkeypatch.setattr(main, "render_video", fake_render_video)

    with TestClient(main.app) as client:
        homepage = client.get("/")
        assert homepage.status_code == 200
        assert 'id="generate-visual-plan"' in homepage.text
        assert "/static/visual-plan.css" in homepage.text
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "動画 export",
                "genre": "解説",
                "video_format": "short",
                "theme": "字幕付きMP4",
            },
        ).json()
        audio = client.post(
            f"/api/projects/{project['id']}/audio",
            files={"file": ("voice.wav", make_wav(), "audio/wav")},
        ).json()

        response = client.post(
            f"/api/projects/{project['id']}/export/video?audio_id={audio['id']}",
            json={"content": "自動生成の字幕。"},
        )
        assert response.status_code == 201
        exported = response.json()
        assert exported["filename"] == "動画 export.mp4"
        assert exported["video_format"] == "short"

        listing = client.get(f"/api/projects/{project['id']}/videos")
        assert listing.status_code == 200
        assert listing.json()[0]["id"] == exported["id"]

        download = client.get(
            f"/api/projects/{project['id']}/videos/{exported['id']}/file"
        )
        assert download.status_code == 200
        assert download.headers["content-type"] == "video/mp4"
        assert download.content == b"test mp4"


def test_video_export_passes_matching_production_data_to_renderer(tmp_path, monkeypatch):
    database_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", database_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(database_path)
    captured = {}

    def fake_render_video(
        content, audio_path, title, video_format, output_path, **kwargs
    ):
        captured.update(kwargs)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"test mp4")

    monkeypatch.setattr(main, "render_video", fake_render_video)
    production_data = {
        "title": "台本連携",
        "audio_settings": "ナースロボ＿タイプＴ",
        "beats": [
            {
                "timecode": "00:00-00:03",
                "narration": "映像に使う台本です。",
                "caption": "台本連携",
                "visual_direction": "紙の図解。",
                "animation": "図を表示。",
                "sound_effect": "なし",
            }
        ],
    }

    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "制作シート連携",
                "genre": "解説",
                "video_format": "short",
                "theme": "制作シートの適用",
            },
        ).json()
        audio = client.post(
            f"/api/projects/{project['id']}/audio",
            files={"file": ("voice.wav", make_wav(), "audio/wav")},
        ).json()
        response = client.post(
            f"/api/projects/{project['id']}/export/video?audio_id={audio['id']}",
            json={
                "content": "映像に使う台本です。",
                "production_data": production_data,
            },
        )

    assert response.status_code == 201
    assert captured["production_data"] == production_data


def test_visual_plan_reviews_photos_and_renders_with_saved_credits(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(main.settings, "database_path", tmp_path / "studio.db")
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main.settings, "gemini_model", "gemini-4-hydrogen")
    monkeypatch.setattr(main.settings, "pexels_api_key", "")
    initialize_database(tmp_path / "studio.db")
    asset = CommonsFile(
        title="File:Sleep memory photo.jpg",
        page_url="https://commons.wikimedia.org/wiki/File:Sleep_memory_photo.jpg",
        thumbnail_url="https://upload.wikimedia.org/wikipedia/commons/thumb/sleep.jpg",
        license_id="cc-by-sa-4.0",
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        artist="Creator",
        attribution="Creator, CC BY-SA 4.0",
    )
    gemini_calls = []

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            assert api_key == "test-key"
            assert model == "gemini-4-hydrogen"
            assert timeout_seconds > 0

        def generate_with_web_search(
            self, prompt, max_tokens, *, web_search, response_schema
        ):
            gemini_calls.append(prompt)
            assert web_search is False
            assert prompt and max_tokens == 2048
            assert response_schema["properties"]["scenes"]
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

    class FakeWikimediaProvider:
        source = "commons"
        source_name = "Wikimedia Commons"

        def __init__(self, timeout_seconds):
            assert timeout_seconds > 0

        def search_images(self, query, limit):
            assert limit == 4
            if query not in {"sleep memory", "rain"}:
                raise AssertionError(f"Unexpected Commons query: {query}")
            return [asset]

        def get_file(self, title):
            assert title == asset.title
            return asset

        def download_image(self, image, destination):
            assert image.title == asset.title
            destination.parent.mkdir(parents=True, exist_ok=True)
            from PIL import Image

            Image.new("RGB", (4, 4), "red").save(destination, format="JPEG")

    def fake_render_video(
        content, audio_path, title, video_format, output_path, visual_scenes=None,
        character_path=None, character_assets=None,
    ):
        assert content == "記憶は睡眠中に整理されます。"
        assert audio_path.is_file()
        assert title == "Visual export"
        assert video_format == "short"
        assert visual_scenes[0].image_path.is_file()
        assert visual_scenes[0].attribution["artist"] == "Creator"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"visual mp4")

    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    monkeypatch.setattr(main, "WikimediaProvider", FakeWikimediaProvider)
    monkeypatch.setattr(main, "render_video", fake_render_video)

    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Visual export",
                "genre": "解説",
                "video_format": "short",
                "theme": "画像・図解",
            },
        ).json()
        audio = client.post(
            f"/api/projects/{project['id']}/audio",
            files={"file": ("voice.wav", make_wav(), "audio/wav")},
        ).json()
        content = "記憶は睡眠中に整理されます。"
        plan_response = client.post(
            f"/api/projects/{project['id']}/visual-plan",
            json={"content": content},
        )
        assert plan_response.status_code == 201
        plan = plan_response.json()
        assert plan["model"] == "gemini-4-hydrogen"
        assert plan["scenes"][0]["candidates"][0]["title"] == asset.title
        assert len(gemini_calls) == 1

        cached = client.post(
            f"/api/projects/{project['id']}/visual-plan",
            json={"content": content},
        )
        assert cached.status_code == 201
        assert cached.json()["cached"] is True
        assert len(gemini_calls) == 1

        searched = client.post(
            f"/api/projects/{project['id']}/visual-plan/{plan['id']}/scenes/1/search",
            json={"query": "rain"},
        )
        assert searched.status_code == 200
        assert searched.json()["image_query"] == "rain"
        assert len(gemini_calls) == 1

        stale = client.post(
            f"/api/projects/{project['id']}/export/video?audio_id={audio['id']}",
            json={
                "content": content + "別の文。",
                "visual_plan_id": plan["id"],
                "selected_images": [{"scene_id": 1, "image_title": asset.title}],
            },
        )
        assert stale.status_code == 409

        response = client.post(
            f"/api/projects/{project['id']}/export/video?audio_id={audio['id']}",
            json={
                "content": content,
                "visual_plan_id": plan["id"],
                "selected_images": [{"scene_id": 1, "image_title": asset.title}],
            },
        )
        assert response.status_code == 201
        exported = response.json()
        assert exported["sources"] == 1

        listing = client.get(f"/api/projects/{project['id']}/videos").json()
        assert listing[0]["sources"][0]["license_name"] == "CC BY-SA 4.0"
        credits = client.get(
            f"/api/projects/{project['id']}/videos/{exported['id']}/credits"
        )
        assert credits.status_code == 200
        credit_text = credits.content.decode("utf-8")
        assert asset.page_url in credit_text
        assert "https://creativecommons.org/licenses/by-sa/4.0/" in credit_text
        assert "変更: 動画用にトリミング・合成" in credit_text
        assert "Creator, CC BY-SA 4.0" in credit_text
