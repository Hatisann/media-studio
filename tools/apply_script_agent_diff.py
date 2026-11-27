import argparse
import json
from pathlib import Path


def apply_script_diff(lecture_path: Path, diff_path: Path) -> dict[str, object]:
    lecture_path = lecture_path.resolve()
    diff_path = diff_path.resolve()
    lecture = json.loads(lecture_path.read_text(encoding="utf-8"))
    diff = json.loads(diff_path.read_text(encoding="utf-8"))

    scenes = lecture.get("remotion", {}).get("scenes")
    if not isinstance(scenes, list):
        raise ValueError("lecture.jsonのremotion.scenesが配列ではありません")

    diff_scenes = diff.get("scenes")
    if not isinstance(diff_scenes, list):
        raise ValueError("台本差分のscenesが配列ではありません")
    if diff.get("scene_count") != len(scenes):
        raise ValueError(
            "台本差分のscene_countとremotion.scenesの件数が一致しません"
        )
    if len(diff_scenes) != len(scenes):
        raise ValueError("台本差分とremotion.scenesのシーン数が一致しません")

    for diff_scene in diff_scenes:
        if not isinstance(diff_scene, dict):
            continue
        index = diff_scene.get("index")
        if not isinstance(index, int) or index < 0 or index >= len(scenes):
            raise ValueError("台本差分に不正なindexがあります")
        narration = diff_scene.get("narration")
        reading_text = diff_scene.get("reading_text")
        if not isinstance(narration, str) or not narration.strip():
            raise ValueError(f"シーン{index}のnarrationが空です")
        if not isinstance(reading_text, str) or not reading_text.strip():
            raise ValueError(f"シーン{index}のreading_textが空です")

        existing = scenes[index]
        if not isinstance(existing, dict):
            raise ValueError(f"シーン{index}がオブジェクトではありません")
        if diff_scene.get("kind") and diff_scene["kind"] != existing.get("kind"):
            raise ValueError(
                f"シーン{index}のkindがlecture.jsonと一致しません"
            )
        existing["narration"] = narration.strip()
        existing["reading_text"] = reading_text.strip()

    if isinstance(diff.get("sections"), list) and diff["sections"]:
        lecture["sections"] = diff["sections"]
    if isinstance(diff.get("examples"), list) and diff["examples"]:
        lecture["examples"] = diff["examples"]
    if isinstance(diff.get("flowchart"), list) and diff["flowchart"]:
        lecture["flowchart"] = diff["flowchart"]
    if isinstance(diff.get("prerequisites"), list) and diff["prerequisites"]:
        lecture["prerequisites"] = diff["prerequisites"]

    normalization_notes = lecture.get("normalization_notes")
    if not isinstance(normalization_notes, list):
        normalization_notes = []
    diff_notes = diff.get("normalization_notes")
    if isinstance(diff_notes, list):
        for note in diff_notes:
            if isinstance(note, dict):
                normalization_notes.append(note)
    lecture["normalization_notes"] = normalization_notes

    lecture_path.write_text(
        json.dumps(lecture, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    review_flags = diff.get("review_flags")
    if isinstance(review_flags, list) and review_flags:
        voice_dir = lecture_path.parent / "voice"
        voice_dir.mkdir(parents=True, exist_ok=True)
        (voice_dir / "review-flags.json").write_text(
            json.dumps(review_flags, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    plan_path = lecture_path.parent / "voice" / "reading-plan.json"
    if plan_path.is_file():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan_scenes = plan.get("scenes")
        if isinstance(plan_scenes, list) and len(plan_scenes) == len(scenes):
            for diff_scene in diff_scenes:
                index = diff_scene["index"]
                plan_scenes[index]["narration"] = diff_scene["narration"].strip()
                plan_scenes[index]["reading_text"] = diff_scene["reading_text"].strip()
            plan["status"] = "ready_for_pronunciation_review"
            plan_path.write_text(
                json.dumps(plan, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    return {
        "target": str(lecture_path),
        "scene_count": len(scenes),
        "review_flag_count": len(review_flags) if isinstance(review_flags, list) else 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Haiku 5.5が作成した台本差分JSONを講義JSONへ反映する",
    )
    parser.add_argument("lecture_json")
    parser.add_argument("script_diff_json")
    args = parser.parse_args()

    result = apply_script_diff(
        Path(args.lecture_json),
        Path(args.script_diff_json),
    )
    print(
        f"Applied script diff: {result['scene_count']} scenes "
        f"({result['review_flag_count']} review flags)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
