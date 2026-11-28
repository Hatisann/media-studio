from __future__ import annotations

import json
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / float(audio.getframerate())


def audit_lecture(lecture_path: Path) -> dict:
    lecture = json.loads(lecture_path.read_text(encoding="utf-8"))
    public_root = ROOT / "remotion" / "public"
    issues = []
    scene_count = 0

    for scene_number, scene in enumerate(
        lecture.get("remotion", {}).get("scenes", []),
        start=1,
    ):
        scene_count += 1
        index = scene.get("index") or scene_number
        voicevox = scene.get("voicevox", {})
        audio_relative = voicevox.get("audio_file")
        reading_text = (scene.get("reading_text") or "").strip()
        narration = (scene.get("narration") or "").strip()

        if not reading_text:
            issues.append({
                "scene": index,
                "kind": "missing_reading_text",
                "detail": "reading_textがありません。",
            })
        if "\n\n\n" in reading_text or "\n\n\n" in narration:
            issues.append({
                "scene": index,
                "kind": "excess_blank_lines",
                "detail": "台本または読み本文に過剰な空行があります。",
            })
        if "エックス座標" in reading_text:
            issues.append({
                "scene": index,
                "kind": "reading_word",
                "detail": "「エックス座標」が読み本文または字幕ソースに残っています。",
            })

        if not audio_relative:
            issues.append({
                "scene": index,
                "kind": "missing_audio_reference",
                "detail": "voicevox.audio_fileがありません。",
            })
            continue

        wav_path = public_root / audio_relative
        if not wav_path.is_file():
            issues.append({
                "scene": index,
                "kind": "missing_wav",
                "detail": str(wav_path.relative_to(ROOT)),
            })
            continue

        measured = wav_duration_seconds(wav_path)
        declared = voicevox.get("duration_seconds")
        if isinstance(declared, (int, float)):
            difference = abs(measured - float(declared))
            if difference > 0.05:
                issues.append({
                    "scene": index,
                    "kind": "wav_duration_mismatch",
                    "detail": f"実尺{measured:.6f}秒、記録{float(declared):.6f}秒、差{difference:.6f}秒。",
                })

    return {
        "lecture": str(lecture_path.relative_to(ROOT)),
        "scene_count": scene_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def main() -> int:
    lecture_path = (
        ROOT
        / "textbooks"
        / "processed"
        / "微分"
        / "スキャン_20261126-2130"
        / "lecture.json"
    )
    result = audit_lecture(lecture_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["issue_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
