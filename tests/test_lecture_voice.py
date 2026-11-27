import json
import sys
import wave
from pathlib import Path


TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from prepare_lecture_voice import prepare_voice_plan
from synthesize_lecture_voice import join_wav_files, wav_duration_seconds
from apply_script_agent_diff import apply_script_diff


def test_unified_template_uses_dynamic_textbook_scene_structure():
    template_path = Path(__file__).resolve().parents[1] / "textbooks" / "lecture.template.json"
    template = json.loads(template_path.read_text(encoding="utf-8"))
    scenes = template["remotion"]["scenes"]

    assert len(scenes) >= 8
    assert [scene["kind"] for scene in scenes] == [
        "title",
        "prerequisite",
        "base-explanation",
        "base-example",
        "base-summary",
        "application-explanation",
        "application-example",
        "application-summary",
        "ending",
    ]
    assert "duration_seconds" not in template["remotion"]


def test_prepare_voice_plan_uses_existing_voicevox_defaults(tmp_path):
    lecture_path = tmp_path / "lecture.json"
    lecture_path.write_text(
        json.dumps(
            {
                "status": "structured",
                "title": "軌跡",
                "unit": "軌跡",
                "summary": "",
                "target_level": "",
                "normalization_notes": [],
                "sections": [],
                "examples": [],
                "flowchart": [],
                "remotion": {
                    "width": 1920,
                    "height": 1080,
                    "fps": 30,
                    "scenes": [
                        {
                            "kind": "title",
                            "title": "軌跡領域",
                            "body": ["範囲を写像する"],
                            "narration": "範囲を写像する。",
                            "reading_text": "はんいをうつす。",
                        }
                    ],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    plan = prepare_voice_plan(lecture_path)

    assert plan["defaults"] == {
        "speed_scale": 1.30,
        "pitch_scale": -0.04,
        "intonation_scale": 1.68,
        "volume_scale": 1.00,
    }
    assert plan["scenes"][0]["speed_scale"] == 1.30
    assert (tmp_path / "voice" / "script.md").is_file()
    assert (tmp_path / "voice" / "reading-plan.json").is_file()
    assert (tmp_path / "voice" / "scenes" / "001.txt").is_file()
    script = (tmp_path / "voice" / "script.md").read_text(encoding="utf-8")
    assert "- ナレーション: 範囲を写像する。" in script
    assert "- 読み本文: はんいをうつす。" in script


def test_apply_haiku_script_diff_updates_narration_and_reading_text(tmp_path):
    lecture_path = tmp_path / "lecture.json"
    lecture = {
        "status": "structured",
        "title": "軌跡",
        "unit": "軌跡",
        "summary": "",
        "target_level": "",
        "normalization_notes": [],
        "sections": [],
        "examples": [],
        "flowchart": [],
        "remotion": {
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "scenes": [
                {"kind": "title", "title": "軌跡", "body": [], "narration": "旧台本"}
            ],
        },
    }
    lecture_path.write_text(json.dumps(lecture, ensure_ascii=False), encoding="utf-8")
    diff_path = tmp_path / "script-diff.json"
    diff_path.write_text(
        json.dumps(
            {
                "scene_count": 1,
                "scenes": [
                    {
                        "index": 0,
                        "kind": "title",
                        "narration": "軌跡を通る点の範囲を考えます。",
                        "reading_text": "軌跡を通る点の範囲を考えます。",
                    }
                ],
                "sections": [],
                "examples": [],
                "flowchart": [],
                "normalization_notes": [],
                "review_flags": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = apply_script_diff(lecture_path, diff_path)
    updated = json.loads(lecture_path.read_text(encoding="utf-8"))

    assert result["scene_count"] == 1
    assert updated["remotion"]["scenes"][0]["narration"] == "軌跡を通る点の範囲を考えます。"
    assert updated["remotion"]["scenes"][0]["reading_text"] == "軌跡を通る点の範囲を考えます。"


def test_join_wav_files_measures_real_duration(tmp_path):
    wav_a = tmp_path / "a.wav"
    wav_b = tmp_path / "b.wav"

    for wav_path, frame_count in ((wav_a, 8000), (wav_b, 4000)):
        with wave.open(str(wav_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(b"\0\0" * frame_count)

    combined = tmp_path / "combined.wav"
    duration = join_wav_files([wav_a, wav_b], combined)

    assert duration == 1.5
    assert wav_duration_seconds(combined) == 1.5
