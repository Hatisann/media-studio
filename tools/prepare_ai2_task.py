import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEXTBOOK_ROOT = ROOT / "textbooks"
INCOMING_ROOT = TEXTBOOK_ROOT / "incoming"
PROCESSED_ROOT = TEXTBOOK_ROOT / "processed"

CANONICAL_SPEC = TEXTBOOK_ROOT / "ai2-production-spec.md"
SCRIPT_AGENT_SPEC = TEXTBOOK_ROOT / "script-agent.prompt.md"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_lecture_dir(unit_name: str, requested_dir: str = "") -> Path:
    if requested_dir:
        candidate = Path(requested_dir).resolve()
        if candidate.is_dir():
            return candidate
        raise FileNotFoundError(requested_dir)

    unit_dir = PROCESSED_ROOT / unit_name
    if not unit_dir.is_dir():
        raise FileNotFoundError(f"抽出済み単元フォルダーがありません: {unit_dir}")

    candidates = sorted(
        (
            path
            for path in unit_dir.iterdir()
            if path.is_dir() and (path / "lecture.json").is_file()
        ),
        key=lambda path: str(path),
    )
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise FileNotFoundError(f"{unit_dir} に lecture.json がありません")
    raise ValueError(
        f"{unit_dir} に教材フォルダーが複数あります。--lecture-dirで指定してください"
    )


def read_required_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(path)
    return path.read_text(encoding="utf-8")


def prepare_ai2_task(unit_name: str, lecture_dir: str = "") -> dict[str, object]:
    if not CANONICAL_SPEC.is_file():
        raise FileNotFoundError(CANONICAL_SPEC)
    if not SCRIPT_AGENT_SPEC.is_file():
        raise FileNotFoundError(SCRIPT_AGENT_SPEC)

    lecture_dir_path = find_lecture_dir(unit_name, lecture_dir)
    required_names = [
        "source.pdf",
        "transcription.md",
        "text.txt",
        "manual-review.md",
        "lecture.json",
        "manifest.json",
        "agent-instructions.txt",
    ]
    required_paths = [
        lecture_dir_path / name
        for name in required_names
    ]
    missing = [str(path) for path in required_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("必須ファイルがありません:\n" + "\n".join(missing))

    canonical_spec = read_required_file(CANONICAL_SPEC)
    script_spec = read_required_file(SCRIPT_AGENT_SPEC)
    lecture_text = read_required_file(lecture_dir_path / "text.txt")
    transcription = read_required_file(lecture_dir_path / "transcription.md")
    lecture_json_text = read_required_file(lecture_dir_path / "lecture.json")
    manifest_text = read_required_file(lecture_dir_path / "manifest.json")
    manual_review = read_required_file(lecture_dir_path / "manual-review.md")
    agent_instructions = read_required_file(lecture_dir_path / "agent-instructions.txt")

    required_read: dict[str, object] = {
        "canonical_spec": {
            "path": str(CANONICAL_SPEC),
            "sha256": sha256(CANONICAL_SPEC),
        },
        "script_agent_spec": {
            "path": str(SCRIPT_AGENT_SPEC),
            "sha256": sha256(SCRIPT_AGENT_SPEC),
        },
    }
    for path in required_paths:
        required_read[path.name] = {
            "path": str(path),
            "sha256": sha256(path),
        }

    task_prompt = f"""# AI2 TASK PROMPT - {unit_name}

このファイルを読んだ時点でセッション開始ゲートが有効になります。

## 絶対ルール

作業開始前に、以下をすべて満たしてください。

1. このファイルを最初から最後まで読む。
2. 埋め込み済みの完全仕様を読む。
3. 埋め込み済みの完成版文字起こしと教材本文を読む。
4. 専用講義データの現在値を確認する。
5. 必読ファイルハッシュを確認する。
6. 不明な箇所を推測せず、確認事項へ残す。
7. 一覧・要約・推定ではなく、教材全体を詳細講義へ展開する。

仕様を読まずに実行した場合は失敗です。
次の指示やツールを実行する前に、セッション開始ゲートを完了してください。

## 完全仕様

{canonical_spec}

## 台本委託仕様

{script_spec}

## 単元情報

- 単元名: `{unit_name}`
- 教材フォルダー: `{lecture_dir_path}`
- 完成版文字起こし: `transcription.md`
- 教材本文: `text.txt`
- 専用講義データ: `lecture.json`

## 必読ファイルハッシュ

```json
{json.dumps(required_read, ensure_ascii=False, indent=2)}
```

ハッシュが一致しない場合は、ファイルが変更された可能性があります。
作業を開始せず、変更箇所を報告してください。

## 現在の講義JSON

```json
{lecture_json_text}
```

## 現在のmanifest

```json
{manifest_text}
```

## 完成版文字起こし

{transcription}

## 教材本文 text.txt

{lecture_text}

## agent-instructions

{agent_instructions}

## 手動補完確認

{manual_review}

## 必須実行工程

1. 教材本文全体を使い、専用講義データへ詳細台本構造を作る。
2. 台本差分を作成し、専用`lecture.json`へ反映する。
3. 前提知識、ナレーション、読み本文、例題、計算、確認事項を人間確認用に表示する。
4. VOICEVOXでシーン別WAVを合成し、実尺を専用`lecture.json`へ反映する。
5. 合成WAVの実尺と字幕区間を基準にRemotionタイムラインを作る。
6. 必要なManim図解を作成し、専用講義データへ`manim.file`を反映する。
7. 専用Compositionでレンダーし、解像度・fps・映像・音声・尺を検証する。
8. 専用出力名を使い、テンプレート出力へ上書き保存しない。

## 作業開始前の応答

作業開始前に、次を短く報告してください。

- セッション開始ゲート完了
- 読み込んだ単元名
- 教材フォルダー
- 教材本文の章数または主要項目
- 不明箇所の有無

この報告後、ユーザー確認が必要な不明箇所がなければ工程を進めます。
"""

    output_path = lecture_dir_path / "AI2_TASK_PROMPT.md"
    output_path.write_text(task_prompt, encoding="utf-8")

    lock_path = lecture_dir_path / "ai2-required-read.json"
    lock_path.write_text(
        json.dumps(
            {
                "unit_name": unit_name,
                "lecture_dir": str(lecture_dir_path),
                "task_prompt": str(output_path),
                "required_read": required_read,
                "status": "ready",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "unit_name": unit_name,
        "lecture_dir": str(lecture_dir_path),
        "task_prompt": str(output_path),
        "required_read": str(lock_path),
        "prompt_chars": len(task_prompt),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="単元ごとのAI2別セッション用完全タスクプロンプトを生成する",
    )
    parser.add_argument("unit_name")
    parser.add_argument("--lecture-dir")
    args = parser.parse_args()

    result = prepare_ai2_task(args.unit_name, args.lecture_dir or "")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
