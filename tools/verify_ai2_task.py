import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_ai2_task(lecture_dir: Path) -> dict[str, object]:
    lecture_dir = lecture_dir.resolve()
    lock_path = lecture_dir / "ai2-required-read.json"
    if not lock_path.is_file():
        raise FileNotFoundError(lock_path)

    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    task_prompt = lecture_dir / "AI2_TASK_PROMPT.md"
    if not task_prompt.is_file():
        raise FileNotFoundError(task_prompt)

    mismatches: list[dict[str, object]] = []
    required_read = lock.get("required_read")
    if not isinstance(required_read, dict):
        raise ValueError("ai2-required-read.jsonのrequired_readが不正です")

    for name, entry in required_read.items():
        if not isinstance(entry, dict):
            mismatches.append({"name": name, "issue": "entryが不正です"})
            continue
        path = Path(str(entry.get("path", "")))
        expected = str(entry.get("sha256", ""))
        if not path.is_file():
            mismatches.append({"name": name, "path": str(path), "issue": "ファイルなし"})
            continue
        actual = sha256(path)
        if actual != expected:
            mismatches.append(
                {
                    "name": name,
                    "path": str(path),
                    "expected": expected,
                    "actual": actual,
                    "issue": "ハッシュ不一致",
                }
            )

    prompt = task_prompt.read_text(encoding="utf-8")
    for name in ("canonical_spec", "script_agent_spec"):
        entry = required_read.get(name)
        if not isinstance(entry, dict):
            continue
        source_path = Path(str(entry.get("path", "")))
        if source_path.is_file():
            source_text = source_path.read_text(encoding="utf-8")
            if source_text not in prompt:
                mismatches.append(
                    {
                        "name": name,
                        "path": str(source_path),
                        "issue": "埋め込み内容が現在のファイルと不一致",
                    }
                )

    required_markers = [
        "# AI2 TASK PROMPT",
        "セッション開始ゲート",
        "必読ファイルハッシュ",
        "完成版文字起こし",
        "教材本文 text.txt",
    ]
    missing_markers = [
        marker
        for marker in required_markers
        if marker not in prompt
    ]

    if mismatches or missing_markers:
        return {
            "status": "failed",
            "task_prompt": str(task_prompt),
            "mismatches": mismatches,
            "missing_markers": missing_markers,
        }

    return {
        "status": "ready",
        "task_prompt": str(task_prompt),
        "required_file_count": len(required_read),
        "prompt_chars": len(prompt),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="AI2別セッション用タスクブリーフと必読ファイルを検証する",
    )
    parser.add_argument("lecture_dir")
    args = parser.parse_args()

    result = verify_ai2_task(Path(args.lecture_dir))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
