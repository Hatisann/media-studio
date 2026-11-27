import argparse
import json
from pathlib import Path


def scene_narration(scene: dict[str, object]) -> str:
    narration = scene.get("narration")
    if isinstance(narration, str) and narration.strip():
        return narration.strip()

    title = str(scene.get("title") or "").strip()
    body = scene.get("body")
    body_lines = [str(line).strip() for line in body if isinstance(line, str) and line.strip()] if isinstance(body, list) else []
    return "。".join([title, *body_lines]).strip("。") + "。"


def format_voice_script_scene(
    index: int,
    title: str,
    kind: str,
    narration: str,
    reading_text: str,
) -> str:
    return (
        f"## シーン{index}: {title}\n"
        f"- 種類: {kind}\n"
        f"- ナレーション: {narration}\n"
        f"- 読み本文: {reading_text}\n"
    )


def prepare_voice_plan(lecture_path: Path, *, force: bool = False) -> dict[str, object]:
    lecture_path = lecture_path.resolve()
    lecture = json.loads(lecture_path.read_text(encoding="utf-8"))
    scenes = lecture.get("remotion", {}).get("scenes", [])
    if not isinstance(scenes, list):
        raise ValueError("remotion.scenes が配列ではありません")

    voice_dir = lecture_path.parent / "voice"
    scenes_dir = voice_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    plan_path = voice_dir / "reading-plan.json"
    if plan_path.exists() and not force:
        raise FileExistsError(
            f"{plan_path} は既に存在します。台本を作り直す場合は --force を付けてください"
        )

    plan_scenes: list[dict[str, object]] = []
    script_parts: list[str] = []

    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            continue
        kind = str(scene.get("kind") or "section")
        title = str(scene.get("title") or f"シーン{index}")
        narration = scene_narration(scene)
        reading_text = scene.get("reading_text")
        if not isinstance(reading_text, str) or not reading_text.strip():
            reading_text = narration
        scene_plan = {
            "index": index,
            "kind": kind,
            "title": title,
            "narration": narration,
            "reading_text": reading_text.strip(),
            "pause_before_seconds": 0.18,
            "speed_scale": 1.30,
            "pitch_scale": -0.04,
            "intonation_scale": 1.68,
            "volume_scale": 1.00,
        }
        plan_scenes.append(scene_plan)
        (scenes_dir / f"{index:03d}.txt").write_text(
            narration,
            encoding="utf-8",
        )
        script_parts.append(
            format_voice_script_scene(
                index,
                title,
                kind,
                narration,
                str(reading_text).strip(),
            )
        )

    plan = {
        "status": "ready_for_pronunciation_review",
        "lecture_json": lecture_path.name,
        "speaker": "ナースロボ＿タイプＴ",
        "defaults": {
            "speed_scale": 1.30,
            "pitch_scale": -0.04,
            "intonation_scale": 1.68,
            "volume_scale": 1.00,
        },
        "workflow": [
            "reading_textとpause_before_secondsを編集する",
            "読み方・アクセント・間を確認する",
            "問題がなければVOICEVOXでシーンごとに合成する",
            "合成後の実WAV尺をlecture.jsonへ書き戻す",
        ],
        "scenes": plan_scenes,
    }
    plan_path.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (voice_dir / "script.md").write_text(
        "\n".join(script_parts),
        encoding="utf-8",
    )
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(
        description="講義JSONからVOICEVOX用台本と読み計画を作成する",
    )
    parser.add_argument("lecture_json", nargs="?", help="講義JSONのパス")
    parser.add_argument("--force", action="store_true", help="読み計画を作り直す")
    args = parser.parse_args()

    lecture_path = Path(
        args.lecture_json
        or "textbooks/lecture.template.json"
    )
    plan = prepare_voice_plan(lecture_path, force=args.force)
    print(
        f"Prepared voice plan: {lecture_path.parent / 'voice' / 'reading-plan.json'} "
        f"({len(plan['scenes'])} scenes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
