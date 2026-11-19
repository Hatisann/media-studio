import io
import json
import sqlite3
import wave
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database import get_connection, initialize_database


def make_wav() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(44100)
        wav.writeframes(b"\0\0" * 441)
    return buffer.getvalue()


def test_homepage_renders():
    with TestClient(main.app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "AI Media Studio" in response.text
    assert "制作する動画1本の作業名" in response.text
    assert "動画の分野・教科" in response.text
    assert "台本JSONを読み込む" in response.text
    assert "出典JSONを読み込む" in response.text
    assert "ナースロボ＿タイプＴ" in response.text
    assert 'id="voicevox-speed" type="range" min="0.5" max="2" step="0.05" value="1.3"' in response.text
    assert "ollama" not in response.text.lower()
    assert "台本を音声化" in response.text
    assert "低コスト校正＋音声化" in response.text
    assert "Shorts台本・制作シートをGeminiで生成" in response.text
    assert "横動画台本・スライド構成をGeminiで生成" in response.text
    assert 'id="short-production-sheet"' in response.text
    assert 'id="long-production-sheet"' in response.text
    assert 'id="pronunciation-use-search" type="checkbox"' in response.text
    assert "アスタリスクだけを読み飛ばします" in response.text
    assert "YMM4向け素材を書き出す" in response.text
    assert "実験機能：YMM4プロジェクトを生成" in response.text
    assert 'id="character-asset-form"' in response.text
    assert 'id="character-asset-list"' in response.text
    assert "OpenAIで台本を作る" not in response.text
    assert "Geminiで台本を作る" not in response.text


def test_default_channels_are_seeded_and_custom_descriptions_are_preserved(tmp_path):
    db_path = tmp_path / "studio.db"
    initialize_database(db_path)

    with get_connection(db_path) as db:
        channels = [dict(row) for row in db.execute(
            "SELECT name, description FROM channels ORDER BY name"
        )]
        assert [channel["name"] for channel in channels] == ["上中里", "東十条", "王子"]
        psychology = next(channel for channel in channels if channel["name"] == "上中里")
        assert "研究デザイン・結果" in psychology["description"]
        db.execute(
            "UPDATE channels SET description = ? WHERE name = ?",
            ("独自の説明", "上中里"),
        )
        db.commit()

    initialize_database(db_path)
    with get_connection(db_path) as db:
        description = db.execute(
            "SELECT description FROM channels WHERE name = ?", ("上中里",)
        ).fetchone()["description"]
    assert description == "独自の説明"


def test_project_lifecycle_script_sources_and_audio(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", upload_dir)
    initialize_database(db_path)
    with TestClient(main.app) as client:
        channel = client.post("/api/channels", json={"name": "Science", "description": ""})
        assert channel.status_code == 201
        project = client.post("/api/projects", json={"channel_id": channel.json()["id"], "name": "Brain", "genre": "Neuroscience", "video_format": "short", "theme": "Memory"})
        assert project.status_code == 201
        project_id = project.json()["id"]
        assert client.put(f"/api/projects/{project_id}/script", json={"content": "Hello script"}).status_code == 200
        assert client.get(f"/api/projects/{project_id}/script").json()["content"] == "Hello script"
        imported_script = client.post(
            f"/api/projects/{project_id}/script/import",
            json={"content": "Imported from JSON"},
        )
        assert imported_script.status_code == 200
        assert client.get(f"/api/projects/{project_id}/script").json()["content"] == "Imported from JSON"
        source = client.post(f"/api/projects/{project_id}/sources", json={"title": "Study", "authors": "A. Author", "publication_year": 2024, "doi": "10.1234/example", "url": "https://example.org", "source_type": "paper", "notes": "Finding"})
        assert source.status_code == 201
        imported_sources = client.post(
            f"/api/projects/{project_id}/sources/import",
            json={"sources": [
                {"title": "Study 2", "authors": "B. Author", "publication_year": 2023},
                {"title": "Study 3", "source_type": "website", "url": "https://example.net"},
            ]},
        )
        assert imported_sources.status_code == 201
        assert len(imported_sources.json()) == 2
        assert client.post(
            f"/api/projects/{project_id}/sources/import",
            json={"sources": [{"title": "Invalid year", "publication_year": 1}]},
        ).status_code == 422
        assert client.get("/api/projects").json()[0]["source_count"] == 3
        audio = client.post(f"/api/projects/{project_id}/audio", files={"file": ("voice.wav", make_wav(), "audio/wav")})
        assert audio.status_code == 201
        assert client.get(f"/api/projects/{project_id}/audio").json()[0]["original_filename"] == "voice.wav"
        assert client.delete(f"/api/projects/{project_id}").status_code == 204
        assert client.get("/api/projects").json() == []


def test_voicevox_audio_generation_is_saved_and_playable(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", upload_dir)
    initialize_database(db_path)
    captured = {}

    class FakeVoiceVoxProvider:
        def list_nurse_robo_styles(self):
            return [{"speaker_id": 47, "name": "ノーマル"}]

        def synthesize_script(self, content, speaker_id, speed_scale):
            captured.update(content=content, speaker_id=speaker_id, speed_scale=speed_scale)
            return make_wav()

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Voice test",
                "genre": "解説",
                "video_format": "short",
                "theme": "テスト",
            },
        ).json()
        response = client.post(
            f"/api/projects/{project['id']}/audio/generate-voicevox",
            json={"content": "読み上げテストです。", "speaker_id": 47, "speed_scale": 1.35},
        )

        assert response.status_code == 201
        generated = response.json()
        assert generated["character"] == "ナースロボ＿タイプＴ"
        assert generated["credit"] == "VOICEVOX:ナースロボ＿タイプＴ"
        assert captured == {
            "content": "読み上げテストです。",
            "speaker_id": 47,
            "speed_scale": 1.35,
        }
        assert client.get(f"/api/projects/{project['id']}/audio").json()[0][
            "original_filename"
        ] == generated["filename"]
        audio_response = client.get(
            f"/api/projects/{project['id']}/audio/{generated['id']}/file"
        )
        assert audio_response.status_code == 200
        assert audio_response.content == make_wav()
        assert audio_response.headers["content-type"] == "audio/wav"
        download_response = client.get(
            f"/api/projects/{project['id']}/audio/{generated['id']}/file?download=true"
        )
        assert download_response.headers["content-disposition"].startswith("attachment;")
        assert client.get(f"/api/projects/{project['id']}/audio/999/file").status_code == 404
        invalid_speed = client.post(
            f"/api/projects/{project['id']}/audio/generate-voicevox",
            json={"content": "読み上げテストです。", "speaker_id": 47, "speed_scale": 2.1},
        )
        assert invalid_speed.status_code == 422
        assert client.delete(
            f"/api/projects/{project['id']}/audio/{generated['id']}"
        ).status_code == 204
        assert not list((upload_dir / str(project["id"])).glob("*.wav"))
        long_result = client.post(
            f"/api/projects/{project['id']}/audio/generate-voicevox",
            json={"content": "あ" * 20000, "speaker_id": 47},
        )
        assert long_result.status_code == 201
        assert captured["content"] == "あ" * 20000
        too_long = client.post(
            f"/api/projects/{project['id']}/audio/generate-voicevox",
            json={"content": "あ" * 20001, "speaker_id": 47},
        )
        assert too_long.status_code == 422


def test_delete_audio_removes_only_selected_record_and_file(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(db_path)
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        payload = {"channel_id": channel["id"], "name": "Test", "genre": "解説", "video_format": "short", "theme": ""}
        first = client.post("/api/projects", json=payload).json()["id"]
        second = client.post("/api/projects", json=payload).json()["id"]
        client.post(f"/api/projects/{first}/audio", files={"file": ("one.wav", make_wav(), "audio/wav")})
        client.post(f"/api/projects/{first}/audio", files={"file": ("two.wav", make_wav(), "audio/wav")})
        items = client.get(f"/api/projects/{first}/audio").json()
        audio_id = items[0]["id"]
        with get_connection(db_path) as db:
            row = db.execute(
                "SELECT m.file_path FROM media_assets m JOIN audio_assets a ON a.media_asset_id=m.id WHERE a.id=?",
                (audio_id,),
            ).fetchone()
        path = Path(row["file_path"])
        assert path.exists()
        assert client.delete(f"/api/projects/{second}/audio/{audio_id}").status_code == 404
        assert path.exists()
        assert client.delete(f"/api/projects/{first}/audio/{audio_id}").status_code == 204
        assert not path.exists()
        assert client.get(f"/api/projects/{first}/audio/{audio_id}/file").status_code == 404
        assert len(client.get(f"/api/projects/{first}/audio").json()) == 1
        assert client.delete(f"/api/projects/{first}/audio/{audio_id}").status_code == 404


def test_delete_audio_preserves_record_when_file_removal_fails(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(db_path)
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説", "video_format": "short", "theme": ""
        }).json()["id"]
        client.post(f"/api/projects/{project}/audio", files={"file": ("one.wav", make_wav(), "audio/wav")})
        audio_id = client.get(f"/api/projects/{project}/audio").json()[0]["id"]
        def fail_unlink(self, missing_ok=False):
            raise PermissionError("locked")
        with monkeypatch.context() as patch:
            patch.setattr(main.Path, "unlink", fail_unlink)
            response = client.delete(f"/api/projects/{project}/audio/{audio_id}")
        assert response.status_code == 500
        assert "削除できませんでした" in response.json()["detail"]
        assert client.get(f"/api/projects/{project}/audio/{audio_id}/file").status_code == 200


def test_delete_audio_rejects_file_outside_project_directory(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(db_path)
    external = tmp_path / "external.wav"
    external.write_bytes(make_wav())
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説", "video_format": "short", "theme": ""
        }).json()["id"]
        client.post(f"/api/projects/{project}/audio", files={"file": ("one.wav", make_wav(), "audio/wav")})
        audio_id = client.get(f"/api/projects/{project}/audio").json()[0]["id"]
        with get_connection(db_path) as db:
            db.execute("UPDATE media_assets SET file_path=? WHERE id=(SELECT media_asset_id FROM audio_assets WHERE id=?)",
                       (str(external), audio_id))
            db.commit()
        assert client.delete(f"/api/projects/{project}/audio/{audio_id}").status_code == 500
        assert external.exists()
        assert len(client.get(f"/api/projects/{project}/audio").json()) == 1


def test_openai_outline_uses_project_context_and_is_not_saved(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "openai_api_key", "test-api-key")
    monkeypatch.setattr(main.settings, "openai_model", "gpt-6-luna")
    initialize_database(db_path)
    captured = {}

    class FakeOpenAIProvider:
        def __init__(self, api_key, model, timeout_seconds):
            captured.update(api_key=api_key, model=model, timeout_seconds=timeout_seconds)

        def generate_text(self, prompt, max_tokens):
            captured["prompt"] = prompt
            captured["max_tokens"] = max_tokens
            return "Luna outline"

    monkeypatch.setattr(main, "OpenAIProvider", FakeOpenAIProvider)
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Memory",
                "genre": "心理学",
                "video_format": "long",
                "theme": "記憶の研究",
            },
        ).json()
        client.post(
            f"/api/projects/{project['id']}/sources",
            json={"title": "Memory Study", "notes": "観察研究"},
        )
        response = client.post(
            f"/api/projects/{project['id']}/script/draft/openai",
        )

        assert response.status_code == 200
        assert response.json() == {
            "task": "script",
            "model": "gpt-6-luna",
            "content": "Luna outline",
        }
        assert client.get(f"/api/projects/{project['id']}/script").json()["content"] == ""

    assert captured["api_key"] == "test-api-key"
    assert captured["model"] == "gpt-6-luna"
    assert captured["timeout_seconds"] == main.settings.openai_timeout_seconds
    assert captured["max_tokens"] == 16384
    assert "記憶の研究" in captured["prompt"]
    assert "Memory Study" in captured["prompt"]
    assert "観察研究" in captured["prompt"]
    assert "研究を根拠にする主張は登録資料" in captured["prompt"]
    assert "完成ナレーション台本" in captured["prompt"]
    assert "星空や濃紺" in captured["prompt"]
    assert "オムニバス形式" in captured["prompt"]
    assert "6〜7章以上" in captured["prompt"]
    assert "関連動画へ誘導" in captured["prompt"]
    assert "完成台本そのものではありません" not in captured["prompt"]


def test_long_script_prompt_uses_registered_expression_names_as_tags():
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        project = db.execute(
            "SELECT 'long' AS video_format, '王子' AS channel_name, '' AS channel_description, "
            "'数学' AS genre, '問題' AS name, '解説' AS theme"
        ).fetchone()
    prompt = main.build_script_prompt(
        project, [], ["通常_口閉じ", "笑顔_目閉じ", "大喜び"]
    )
    assert "通常_口閉じ、笑顔_目閉じ、大喜び" in prompt
    assert "[[表情:表情名]]" in prompt
    assert "一覧にない表情名は作らないでください" in prompt


def test_short_script_prompt_requests_a_structured_production_sheet():
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        project = db.execute(
            "SELECT 'short' AS video_format, '王子' AS channel_name, '' AS channel_description, "
            "'数学' AS genre, '問題' AS name, '解説' AS theme"
        ).fetchone()
    prompt = main.build_script_prompt(project, [])
    assert "Shorts向け" in prompt
    assert "55〜90秒" in prompt
    assert "350〜550文字" in prompt
    assert "タイムコード付き制作シート" in prompt
    assert "ブロック崩し" in prompt
    assert "ナースロボ＿タイプＴ" in prompt
    assert "意味の通らないAIギャグ" in prompt
    assert "ゆっくり霊夢" not in prompt
    assert "出典未登録" in prompt


def test_short_gemini_draft_returns_voice_script_and_separate_production_sheet(
    tmp_path, monkeypatch
):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-api-key")
    monkeypatch.setattr(main.settings, "gemini_model", "gemini-4-hydrogen")
    initialize_database(db_path)
    captured = {}
    generated = {
        "title": "なぜ坂を登る？",
        "audio_settings": "ナースロボ＿タイプＴ、1.30倍。BPM135の電子音BGM、約-22dB。",
        "beats": [
            {
                "timecode": "00:00-00:04",
                "narration": "この立体は、坂を登っているように見える。",
                "caption": "坂を登る？",
                "visual_direction": "中央キャンバスに坂と黒いシルエットを置く。",
                "animation": "立体を坂の上方向へポップインさせる。",
                "sound_effect": "00:00に控えめなピコン。",
            },
            {
                "timecode": "00:04-00:08",
                "narration": "だが、実際には重心が下がっているのだ。",
                "caption": "実は下がる",
                "visual_direction": "重心を示す赤い点と矢印を追加する。",
                "animation": "赤い点を下へ移動させる。",
                "sound_effect": "なし",
            },
        ],
    }

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            captured.update(api_key=api_key, model=model, timeout_seconds=timeout_seconds)

        def generate_with_web_search(
            self, prompt, max_tokens, *, web_search, response_schema
        ):
            captured.update(
                prompt=prompt,
                max_tokens=max_tokens,
                web_search=web_search,
                response_schema=response_schema,
            )
            return {"text": json.dumps(generated, ensure_ascii=False)}

    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "王子"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "ショート",
                "genre": "数学",
                "video_format": "short",
                "theme": "不思議な立体の動き",
            },
        ).json()
        response = client.post(f"/api/projects/{project['id']}/script/draft/gemini")

        assert response.status_code == 200
        data = response.json()
        assert data["content"] == "\n".join(
            beat["narration"] for beat in generated["beats"]
        )
        assert data["narration_char_count"] == len(
            "".join(beat["narration"] for beat in generated["beats"])
        )
        assert data["production_data"] == generated
        assert "なぜ坂を登る？" in data["production_sheet"]
        assert "【00:00-00:04】" in data["production_sheet"]
        assert "効果音: なし" in data["production_sheet"]
        assert client.get(f"/api/projects/{project['id']}/script").json()["content"] == ""

    assert captured["web_search"] is False
    assert captured["max_tokens"] == 12288
    assert captured["response_schema"]["properties"]["beats"]
    assert "紙テクスチャ" in captured["prompt"]


def test_gemini_outline_uses_project_context_and_is_not_saved(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-api-key")
    monkeypatch.setattr(main.settings, "gemini_model", "gemini-4-hydrogen")
    initialize_database(db_path)
    captured = {}

    generated = {
        "title": "記憶の不思議",
        "audio_settings": "ナースロボ＿タイプＴ、BGMは落ち着いたインスト。",
        "global_visual_direction": "濃紺背景に白い図解スライド。",
        "opening": [
            {
                "timecode": "00:00-00:30",
                "narration": "記憶の常識を覆す話を紹介する。",
                "caption": "記憶の不思議",
                "slide_direction": "タイトルと抽象背景を表示する。",
                "sound_effect": "なし",
            }
        ],
        "chapters": [
            {
                "title": f"記憶の例 {number}",
                "eye_catch": "黒背景に白い明朝体で章タイトルを表示。",
                "beats": [
                    {
                        "timecode": f"00:{30 + number:02}-01:00",
                        "narration": f"記憶の仕組みを説明する{number}。",
                        "caption": f"第{number}の例",
                        "slide_direction": "比較図を表示する。",
                        "sound_effect": "数値に決定音。",
                    }
                ],
            }
            for number in range(1, 7)
        ],
        "ending": [
            {
                "timecode": "06:00-06:15",
                "narration": "記憶の仕組みを振り返る。",
                "caption": "まとめ",
                "slide_direction": "全章の図を並べる。",
                "sound_effect": "なし",
            }
        ],
    }

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            captured.update(api_key=api_key, model=model, timeout_seconds=timeout_seconds)

        def generate_with_web_search(
            self, prompt, max_tokens, *, web_search, response_schema
        ):
            captured.update(
                prompt=prompt,
                max_tokens=max_tokens,
                web_search=web_search,
                response_schema=response_schema,
            )
            return {"text": json.dumps(generated, ensure_ascii=False)}

    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Memory",
                "genre": "心理学",
                "video_format": "long",
                "theme": "記憶の研究",
            },
        ).json()
        client.post(
            f"/api/projects/{project['id']}/sources",
            json={"title": "Memory Study", "notes": "観察研究"},
        )
        response = client.post(
            f"/api/projects/{project['id']}/script/draft/gemini",
        )

        assert response.status_code == 200
        data = response.json()
        assert data["task"] == "script"
        assert data["model"] == "gemini-4-hydrogen"
        assert data["content"].startswith("記憶の常識")
        assert data["chapter_count"] == 6
        assert "【第6章: 記憶の例 6】" in data["production_sheet"]
        assert client.get(f"/api/projects/{project['id']}/script").json()["content"] == ""

    assert captured["api_key"] == "test-api-key"
    assert captured["model"] == "gemini-4-hydrogen"
    assert captured["timeout_seconds"] == main.settings.gemini_timeout_seconds
    assert captured["max_tokens"] == 65536
    assert captured["web_search"] is False
    assert captured["response_schema"]["properties"]["chapters"]
    assert "記憶の研究" in captured["prompt"]
    assert "Memory Study" in captured["prompt"]
    assert "観察研究" in captured["prompt"]
    assert "研究を根拠にする主張は登録資料" in captured["prompt"]
    assert "完成ナレーション台本" in captured["prompt"]
    assert "章数は固定しません" in captured["prompt"]


def test_pronunciation_suggestion_uses_gemini_and_is_not_saved(
    tmp_path, monkeypatch
):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-gemini-key")
    initialize_database(db_path)
    captured = {}

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            captured.update(api_key=api_key, model=model, timeout_seconds=timeout_seconds)

        def generate_with_web_search(self, prompt, max_tokens, *, web_search, response_schema, on_response):
            captured.update(
                prompt=prompt,
                max_tokens=max_tokens,
                web_search=web_search,
                response_schema=response_schema,
            )
            return {
                "text": (
                    '{"changes":['
                    '{"original":"凍雨","replacement":"とうう","category":"reading",'
                    '"reason":"用語集で読みを確認"}]}'
                ),
                "sources": [
                    {
                        "url": "https://example.org/glossary",
                        "title": "用語集",
                    }
                ],
                "search_queries": ["凍雨 読み"],
                "search_suggestions": "<div>Search</div>",
                "search_warning": None,
            }

    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            captured["voicevox_content"] = content
            captured["speaker_id"] = speaker_id
            return [{"text": content, "kana": "トウウ"}]

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr(
        main.settings, "gemini_model", "gemini-4-hydrogen"
    )
    monkeypatch.setattr(
        main.settings, "gemini_pronunciation_model", "gemini-low-cost-test"
    )
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "東十条"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Pronunciation",
                "genre": "気象",
                "video_format": "short",
                "theme": "凍雨",
            },
        ).json()
        response = client.post(
            f"/api/projects/{project['id']}/script/pronunciation",
            json={
                "content": "**凍雨**とは何でしょう。",
                "speaker_id": 47,
                "use_web_search": True,
            },
        )

        assert response.status_code == 200
        response_data = response.json()
        assert response_data["model"] == "gemini-low-cost-test"
        assert response_data["voice_text"] == "とううとは何でしょう。"
        assert response_data["changes"][0]["replacement"] == "とうう"
        assert response_data["sources"] == [
            {"url": "https://example.org/glossary", "title": "用語集"}
        ]
        assert response_data["search_queries"] == ["凍雨 読み"]
        assert response_data["search_suggestions"] == "<div>Search</div>"
        assert response_data["search_warning"] is None
        assert response_data["voicevox_analysis"] == [
            {"text": "**凍雨**とは何でしょう。", "kana": "トウウ"}
        ]
        assert client.get(f"/api/projects/{project['id']}/script").json()["content"] == ""
        streamed = client.post(
            f"/api/projects/{project['id']}/script/pronunciation/stream",
            json={
                "content": "**凍雨**とは何でしょう。",
                "speaker_id": 47,
                "use_web_search": True,
            },
        )
        events = [json.loads(line) for line in streamed.text.splitlines()]
        assert [(event["type"], event.get("phase")) for event in events] == [
            ("phase", "voicevox"), ("phase", "gemini"), ("result", None)
        ]
        assert events[-1]["data"] == response_data

    assert captured["api_key"] == "test-gemini-key"
    assert captured["model"] == "gemini-low-cost-test"
    assert captured["timeout_seconds"] == main.settings.gemini_timeout_seconds
    assert captured["max_tokens"] == 4096
    assert captured["web_search"] is True
    schema = captured["response_schema"]
    assert schema["required"] == ["changes"]
    assert schema["properties"]["changes"]["items"]["$ref"] == "#/$defs/PronunciationCorrection"
    assert schema["$defs"]["PronunciationCorrection"]["required"] == [
        "original", "replacement", "category", "reason",
    ]
    assert captured["voicevox_content"] == "**凍雨**とは何でしょう。"
    assert captured["speaker_id"] == 47
    assert "小数点、数字、単位や助数詞" in captured["prompt"]
    assert "原稿の意味・情報・話者の意図を一切変えない" in captured["prompt"]
    assert "語句の言い換え、用語の訂正、事実確認" in captured["prompt"]
    assert "負号・正号、小数点、数字、単位や助数詞を一つのまとまり" in captured["prompt"]
    assert "対象箇所の前後を含む" in captured["prompt"]
    assert "アプリが全出現箇所に同じ置換を適用します" in captured["prompt"]
    assert "根拠のない断定をしない" in captured["prompt"]
    assert "`**`だけを除去済み" in captured["prompt"]
    assert '"voice_text"' not in captured["prompt"]


def test_pronunciation_changes_apply_to_all_matching_source_spans():
    change = main.PronunciationCorrection(
        original="凍雨",
        replacement="とうう",
        category="reading",
        reason="読みの確認",
    )
    assert main.apply_pronunciation_changes(
        "**凍雨**について。凍雨が降る。",
        [change],
    ) == "とううについて。とううが降る。"

    missing = main.PronunciationCorrection(
        original="霧雪",
        replacement="むせつ",
        category="reading",
        reason="読みの確認",
    )
    with pytest.raises(ValueError, match=r'"霧雪".*原稿にありません'):
        main.apply_pronunciation_changes("凍雨", [missing])


def test_number_pronunciation_change_must_include_the_full_signed_value():
    partial = main.PronunciationCorrection(
        original="15℃",
        replacement="マイナスじゅうごど",
        category="number",
        reason="数値の読み",
    )
    with pytest.raises(ValueError, match="数値の一部だけ"):
        main.apply_pronunciation_changes("-15℃以下", [partial])

    complete = main.PronunciationCorrection(
        original="-15℃",
        replacement="マイナスじゅうごど",
        category="number",
        reason="数値の読み",
    )
    assert main.apply_pronunciation_changes("-15℃以下", [complete]) == "マイナスじゅうごど以下"


def test_pronunciation_suggestion_requires_gemini_api_key(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    initialize_database(db_path)
    with TestClient(main.app) as client:
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Pronunciation",
                "genre": "解説",
                "video_format": "short",
                "theme": "読み",
            },
        ).json()
        response = client.post(
            f"/api/projects/{project['id']}/script/pronunciation",
            json={"content": "凍雨", "speaker_id": 47},
        )
        streamed = client.post(
            f"/api/projects/{project['id']}/script/pronunciation/stream",
            json={"content": "凍雨", "speaker_id": 47},
        )

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]
    assert '"type": "error"' in streamed.text
    assert "GEMINI_API_KEY" in streamed.text


def test_pronunciation_stream_reports_provider_failure_after_phase(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(db_path)

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return [{"text": content}]

    class FailingGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            pass

        def generate_with_web_search(self, prompt, max_tokens, *, web_search, response_schema, on_response):
            raise main.GeminiError("Gemini timeout")

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr(main, "GeminiProvider", FailingGeminiProvider)
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説",
            "video_format": "short", "theme": "読み",
        }).json()["id"]
        response = client.post(
            f"/api/projects/{project}/script/pronunciation/stream",
            json={"content": "凍雨", "speaker_id": 47},
        )
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events == [
        {"type": "phase", "phase": "voicevox"},
        {"type": "phase", "phase": "gemini"},
        {"type": "error", "detail": "Gemini timeout"},
    ]


@pytest.mark.parametrize(
    ("result_text", "expected_detail"),
    [
        ('{"voice_text":"private text"', "JSON形式"),
        ('{"voice_text":"private text"}', "必須項目の欠落"),
        ('{"changes":[{"original":"a","replacement":"b",'
         '"category":"invalid","reason":"private reason"}]}', "不正な値"),
        (json.dumps({"changes": [{
            "original": "a", "replacement": "b", "category": "reading", "reason": "r"
        }] * 11}), "上限を超えています"),
    ],
)
def test_pronunciation_invalid_results_are_reported_without_response_contents(
    tmp_path, monkeypatch, result_text, expected_detail
):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(db_path)

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return [{"text": content}]

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            pass

        def generate_with_web_search(self, prompt, max_tokens, *, web_search, response_schema, on_response):
            return {"text": result_text}

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説",
            "video_format": "short", "theme": "読み",
        }).json()["id"]
        url = f"/api/projects/{project}/script/pronunciation"
        payload = {"content": "凍雨", "speaker_id": 47}
        response = client.post(url, json=payload)
        streamed = client.post(f"{url}/stream", json=payload)

    assert response.status_code == 502
    assert expected_detail in response.json()["detail"]
    assert "private" not in response.text
    events = [json.loads(line) for line in streamed.text.splitlines()]
    assert events[-1] == {"type": "error", "detail": response.json()["detail"]}
    assert "private" not in streamed.text


@pytest.mark.parametrize(
    ("raw", "expected_error"),
    [
        (b"not-json", "不正なJSON応答"),
        (json.dumps({"candidates": [{
            "content": {"parts": [{"text": '{"voice_text":"private text"'}]},
            "groundingMetadata": {
                "webSearchQueries": ["test"],
                "groundingChunks": [{"web": {"uri": "https://example.org", "title": "test"}}],
                "searchEntryPoint": {"renderedContent": "<div>Search</div>"},
            },
        }]}).encode(), "JSON形式"),
        (json.dumps({"candidates": [{
            "finishReason": "MAX_TOKENS",
            "content": {"parts": [{"text": "partial result"}]},
        }]}).encode(), "途中切れ"),
        (json.dumps({"candidates": [{
            "content": {"parts": [{"text": "no search results"}]},
        }]}).encode(), "JSON形式"),
    ],
)
def test_pronunciation_response_is_saved_before_validation(
    tmp_path, monkeypatch, raw, expected_error
):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(db_path)

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return [{"text": content}]

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr("app.providers.gemini.urlopen", lambda *args, **kwargs: io.BytesIO(raw))
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        data = {"channel_id": channel["id"], "name": "Test", "genre": "解説",
                "video_format": "short", "theme": "読み"}
        project = client.post("/api/projects", json=data).json()["id"]
        other_project = client.post("/api/projects", json=data).json()["id"]
        base = f"/api/projects/{project}/script/pronunciation"
        response = client.post(f"{base}/stream", json={"content": "凍雨", "speaker_id": 47})
        events = [json.loads(line) for line in response.text.splitlines()]
        assert events[-1]["type"] == "error"
        assert expected_error in events[-1]["detail"]
        assert "private text" not in response.text

        initialize_database(db_path)
        history = client.get(f"{base}/responses").json()
        assert len(history) == 1
        response_id = history[0]["id"]
        assert history[0]["model"] == main.settings.gemini_pronunciation_model
        assert "response" not in history[0]
        downloaded = client.get(f"{base}/responses/{response_id}")
        assert downloaded.content == raw
        assert downloaded.headers["cache-control"] == "no-store"
        assert client.get(
            f"/api/projects/{other_project}/script/pronunciation/responses/{response_id}"
        ).status_code == 404
        assert client.delete(
            f"/api/projects/{other_project}/script/pronunciation/responses/{response_id}"
        ).status_code == 404
        assert client.delete(f"{base}/responses/{response_id}").status_code == 204
        assert client.get(f"{base}/responses/{response_id}").status_code == 404
        assert client.get(f"{base}/responses").json() == []


def test_pronunciation_success_response_is_saved_and_deleted_with_project(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(db_path)
    raw = json.dumps({"candidates": [{
        "content": {"parts": [{"text": (
            '{"changes":[{"original":"凍雨","replacement":"とうう",'
            '"category":"reading","reason":"読み確認"}]}'
        )}]},
        "groundingMetadata": {
            "webSearchQueries": ["test"],
            "groundingChunks": [{"web": {"uri": "https://example.org", "title": "test"}}],
            "searchEntryPoint": {"renderedContent": "<div>Search</div>"},
        },
    }]}).encode()

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return [{"text": content}]

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr("app.providers.gemini.urlopen", lambda *args, **kwargs: io.BytesIO(raw))
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説",
            "video_format": "short", "theme": "読み",
        }).json()["id"]
        base = f"/api/projects/{project}/script/pronunciation"
        result = client.post(
            base,
            json={"content": "凍雨", "speaker_id": 47, "use_web_search": True},
        )
        assert result.status_code == 200
        assert result.json()["voice_text"] == "とうう"
        response_id = client.get(f"{base}/responses").json()[0]["id"]
        assert client.get(f"{base}/responses/{response_id}").content == raw
        assert client.delete(f"/api/projects/{project}").status_code == 204
        with get_connection(db_path) as db:
            assert db.execute("SELECT COUNT(*) FROM gemini_pronunciation_responses").fetchone()[0] == 0


def test_pronunciation_uses_no_search_by_default(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    initialize_database(db_path)
    raw = json.dumps({"candidates": [{
        "finishReason": "STOP",
        "content": {"parts": [{"text": (
            '{"changes":[{"original":"凍雨","replacement":"とうう",'
            '"category":"reading","reason":"読み確認"}]}'
        )}]},
    }]}).encode()

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return [{"text": content}]

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr("app.providers.gemini.urlopen", lambda *args, **kwargs: io.BytesIO(raw))
    with TestClient(main.app) as client:
        channel = client.get("/api/channels").json()[0]
        project = client.post("/api/projects", json={
            "channel_id": channel["id"], "name": "Test", "genre": "解説",
            "video_format": "short", "theme": "読み",
        }).json()["id"]
        base = f"/api/projects/{project}/script/pronunciation"
        payload = {"content": "凍雨", "speaker_id": 47}
        response = client.post(base, json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["voice_text"] == "とうう"
        assert data["sources"] == []
        assert data["search_queries"] == []
        assert "Google検索は使用していません" in data["search_warning"]
        streamed = client.post(f"{base}/stream", json=payload)
        events = [json.loads(line) for line in streamed.text.splitlines()]
        assert events[-1] == {"type": "result", "data": data}
        assert len(client.get(f"{base}/responses").json()) == 2


def test_pronunciation_response_save_failure_is_reported(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(main, "get_script_draft_context", lambda project_id: (None, []))

    class FakeVoiceVoxProvider:
        def analyze_pronunciation(self, content, speaker_id):
            return []

    class FakeGeminiProvider:
        def __init__(self, api_key, model, timeout_seconds):
            pass

        def generate_with_web_search(self, prompt, max_tokens, *, web_search, response_schema, on_response):
            on_response(b"response")

    @contextmanager
    def failing_connection():
        raise sqlite3.OperationalError("disk unavailable")
        yield

    monkeypatch.setattr(main, "get_voicevox_provider", FakeVoiceVoxProvider)
    monkeypatch.setattr(main, "GeminiProvider", FakeGeminiProvider)
    monkeypatch.setattr(main, "get_connection", failing_connection)
    events = main.pronunciation_events(
        1, main.PronunciationRequest(content="test", speaker_id=47)
    )
    assert next(events)["phase"] == "voicevox"
    assert next(events)["phase"] == "gemini"
    with pytest.raises(main.HTTPException) as exc:
        next(events)
    assert exc.value.status_code == 502
    assert "保存に失敗しました" in exc.value.detail


def test_openai_outline_requires_api_key_and_reports_non_secret_status(monkeypatch):
    monkeypatch.setattr(main.settings, "openai_api_key", "")
    with TestClient(main.app) as client:
        assert client.get("/api/openai/status").json() == {
            "configured": False,
            "model": main.settings.openai_model,
        }
        response = client.post("/api/projects/1/script/draft/openai")

    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


def test_gemini_outline_requires_api_key_and_reports_non_secret_status(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    initialize_database(db_path)
    with TestClient(main.app) as client:
        assert client.get("/api/gemini/status").json() == {
            "configured": False,
            "model": main.settings.gemini_model,
        }
        channel = next(
            item for item in client.get("/api/channels").json()
            if item["name"] == "上中里"
        )
        project = client.post(
            "/api/projects",
            json={
                "channel_id": channel["id"],
                "name": "Memory",
                "genre": "心理学",
                "video_format": "long",
                "theme": "記憶の研究",
            },
        ).json()
        response = client.post(f"/api/projects/{project['id']}/script/draft/gemini")

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def test_rejects_bad_audio_and_missing_channel(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.db"
    monkeypatch.setattr(main.settings, "database_path", db_path)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path / "uploads")
    initialize_database(db_path)
    with TestClient(main.app) as client:
        assert client.post("/api/projects", json={"channel_id": 100, "name": "X", "genre": "Y", "video_format": "long", "theme": ""}).status_code == 404
        channel = client.post("/api/channels", json={"name": "A"}).json()
        project = client.post("/api/projects", json={"channel_id": channel["id"], "name": "X", "genre": "Y", "video_format": "long", "theme": ""}).json()
        response = client.post(f"/api/projects/{project['id']}/audio", files={"file": ("fake.wav", b"not wave", "audio/wav")})
        assert response.status_code == 400


def test_serves_synthv_import_script():
    with TestClient(main.app) as client:
        response = client.get("/static/synthv_import.js")

    assert response.status_code == 200
    assert "SV.getHostClipboard()" in response.text
    assert "addGroupReference" in response.text
