import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from prepare_ai2_task import prepare_ai2_task
from verify_ai2_task import verify_ai2_task


def test_prepare_ai2_task_embeds_spec_and_unit_text(tmp_path):
    unit = "微分"
    lecture_dir = tmp_path / "processed" / unit / "教材"
    lecture_dir.mkdir(parents=True)
    for name in (
        "source.pdf",
        "transcription.md",
        "text.txt",
        "manual-review.md",
        "lecture.json",
        "manifest.json",
        "agent-instructions.txt",
    ):
        (lecture_dir / name).write_text(
            "教材本文" if name.endswith(".txt") or name.endswith(".md") else b"%PDF".decode(),
            encoding="utf-8",
        )

    original_processed = __import__("prepare_ai2_task").PROCESSED_ROOT
    __import__("prepare_ai2_task").PROCESSED_ROOT = tmp_path / "processed"
    try:
        result = prepare_ai2_task(unit, str(lecture_dir))
    finally:
        __import__("prepare_ai2_task").PROCESSED_ROOT = original_processed

    task_path = Path(result["task_prompt"])
    lock_path = Path(result["required_read"])
    prompt = task_path.read_text(encoding="utf-8")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))

    assert "# AI2 TASK PROMPT - 微分" in prompt
    assert "# AI2講義動画制作 完全仕様" in prompt
    assert "教材本文" in prompt
    assert "セッション開始ゲート" in prompt
    assert (ROOT / "textbooks" / "ai2-production-spec.md").read_text(
        encoding="utf-8"
    ) in prompt
    assert (ROOT / "textbooks" / "script-agent.prompt.md").read_text(
        encoding="utf-8"
    ) in prompt
    assert lock["status"] == "ready"
    assert len(lock["required_read"]) >= 9


def test_verify_ai2_task_rejects_stale_embedded_spec(tmp_path):
    unit = "微分"
    lecture_dir = tmp_path / "processed" / unit / "教材"
    lecture_dir.mkdir(parents=True)
    for name in (
        "source.pdf",
        "transcription.md",
        "text.txt",
        "manual-review.md",
        "lecture.json",
        "manifest.json",
        "agent-instructions.txt",
    ):
        (lecture_dir / name).write_text(
            "教材本文" if name != "source.pdf" else "%PDF",
            encoding="utf-8",
        )

    import prepare_ai2_task as prepare_module

    old_processed = prepare_module.PROCESSED_ROOT
    prepare_module.PROCESSED_ROOT = tmp_path / "processed"
    try:
        prepare_ai2_task(unit, str(lecture_dir))
    finally:
        prepare_module.PROCESSED_ROOT = old_processed

    result = verify_ai2_task(lecture_dir)

    assert result["status"] == "ready"
    assert result["required_file_count"] >= 9

    prompt_path = lecture_dir / "AI2_TASK_PROMPT.md"
    prompt = prompt_path.read_text(encoding="utf-8")
    stale_prompt = prompt.replace(
        "## 教材内容の忠実性",
        "## 古い教材内容の忠実性",
        1,
    )
    assert stale_prompt != prompt
    prompt_path.write_text(stale_prompt, encoding="utf-8")

    stale_result = verify_ai2_task(lecture_dir)

    assert stale_result["status"] == "failed"
    assert any(
        mismatch["issue"] == "埋め込み内容が現在のファイルと不一致"
        for mismatch in stale_result["mismatches"]
    )
