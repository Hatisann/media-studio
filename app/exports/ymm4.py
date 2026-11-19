import copy
import io
import json
import re
import wave
import zipfile
from collections.abc import Iterable
from typing import Any


NURSE_ROBO_NAME = "ナースロボ＿タイプＴ"
CAPTION_MAX_LENGTH = 36
EXPRESSION_DIRECTIVE_PATTERN = re.compile(r"\[\[表情:([^\]\r\n]{1,30})\]\]")
EXPERIMENTAL_FRAMES_PER_SECOND = 60
EXPERIMENTAL_CHARACTERS_PER_SECOND = 5


def strip_nonspoken_markers(content: str) -> str:
    return EXPRESSION_DIRECTIVE_PATTERN.sub("", content).replace("**", "")


def script_segments_with_expressions(
    content: str,
    default_expression: str = "通常",
) -> list[tuple[str, str]]:
    segments: list[tuple[str, str]] = []
    active_expression = default_expression

    def append_text(text: str) -> None:
        for segment in re.split(r"(?<=[。！？!?])\s*", text.strip()):
            cleaned = segment.strip()
            if cleaned:
                segments.append((cleaned, active_expression))

    for line in content.splitlines():
        position = 0
        for directive in EXPRESSION_DIRECTIVE_PATTERN.finditer(line):
            append_text(line[position:directive.start()])
            active_expression = directive.group(1).strip()
            position = directive.end()
        append_text(line[position:])
    return segments


def script_segments(content: str) -> list[str]:
    return [
        segment
        for segment, _ in script_segments_with_expressions(content, default_expression="")
    ]


def build_script_text(content: str) -> str:
    segments = script_segments(strip_nonspoken_markers(content))
    if not segments:
        raise ValueError("台本に読み上げる文章がありません")
    lines = []
    for segment in segments:
        escaped = segment.replace("「", r"\「").replace("」", r"\」")
        lines.append(f"{NURSE_ROBO_NAME}「{escaped}」")
    return "\n".join(lines) + "\n"


def caption_segments(segments: Iterable[str]) -> list[str]:
    captions: list[str] = []
    for segment in segments:
        remaining = segment
        while len(remaining) > CAPTION_MAX_LENGTH:
            split_at = max(
                remaining.rfind(mark, 0, CAPTION_MAX_LENGTH + 1)
                for mark in ("。", "！", "？", "!", "?", "、", " ")
            )
            if split_at < CAPTION_MAX_LENGTH // 2:
                split_at = CAPTION_MAX_LENGTH
            captions.append(remaining[:split_at].strip())
            remaining = remaining[split_at:].strip()
        if remaining:
            captions.append(remaining)
    return captions


def _srt_timestamp(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def build_srt(content: str, duration_seconds: float) -> str:
    captions = caption_segments(script_segments(content))
    if not captions:
        raise ValueError("字幕にする文章がありません")
    duration_ms = round(duration_seconds * 1000)
    if duration_ms < len(captions):
        raise ValueError("音声が短すぎて字幕の時間を割り当てられません")

    total_weight = sum(len(caption) for caption in captions)
    elapsed_weight = 0
    start_ms = 0
    blocks = []
    for index, caption in enumerate(captions, start=1):
        elapsed_weight += len(caption)
        remaining_captions = len(captions) - index
        end_ms = round(duration_ms * elapsed_weight / total_weight)
        end_ms = min(max(start_ms + 1, end_ms), duration_ms - remaining_captions)
        blocks.append(
            f"{index}\n{_srt_timestamp(start_ms)} --> {_srt_timestamp(end_ms)}\n{caption}"
        )
        start_ms = end_ms
    return "\n\n".join(blocks) + "\n"


def wav_duration_seconds(wav_data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(wav_data), "rb") as wav:
            if wav.getcomptype() != "NONE" or wav.getframerate() <= 0:
                raise ValueError("PCM WAVではありません")
            return wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError) as exc:
        raise ValueError("有効なPCM WAVファイルではありません") from exc


def build_ymm4_package(content: str, wav_data: bytes) -> bytes:
    duration = wav_duration_seconds(wav_data)
    script_text = build_script_text(content)
    subtitles = build_srt(content, duration)
    instructions = (
        "AI Media Studioから出力したYMM4素材です。\n\n"
        "・ymm4_script.txt：YMM4の「ツール → 台本読み込み」から読み込み、"
        "VOICEVOX連携済みのナースロボ＿タイプＴの音声アイテムを作成します。\n"
        "・subtitles.srt：字幕アイテムとして読み込めます。タイミングは音声全体の長さと"
        "文字数から計算した概算です。公開前に音声と照らして調整してください。\n"
        "・voice.wav：AI Media Studioに保存されているWAVです。ドラッグして読み込めます。\n\n"
        "SRTのタイミングは音声認識による発話位置合わせではありません。"
        "台本読み込みとWAVの両方を同時に使うと音声が重なるため、用途に応じて選んでください。\n"
        "VOICEVOX:ナースロボ＿タイプＴ のクレジット表記と音声ライブラリ規約を確認してください。\n"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("ymm4_script.txt", script_text.encode("utf-8-sig"))
        archive.writestr("subtitles.srt", subtitles.encode("utf-8-sig"))
        archive.writestr("voice.wav", wav_data)
        archive.writestr("README.txt", instructions.encode("utf-8-sig"))
    return output.getvalue()


def build_experimental_ymmp(template_data: bytes, content: str) -> bytes:
    try:
        project = json.loads(template_data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("YMM4プロジェクトをJSONとして読み込めません") from exc
    if not isinstance(project, dict):
        raise ValueError("YMM4プロジェクトの形式が不正です")

    timeline = project.get("Timeline")
    if not isinstance(timeline, dict) or not isinstance(timeline.get("Items"), list):
        raise ValueError("YMM4プロジェクトにTimeline.Itemsがありません")

    items = timeline["Items"]
    voice_items = [
        item
        for item in items
        if isinstance(item, dict)
        and "VoiceItem" in str(item.get("$type", ""))
    ]
    if not voice_items:
        raise ValueError(
            "テンプレートに音声アイテムがありません。YMM4でナースロボ＿タイプＴの"
            "音声アイテムを1つ作成して保存してください"
        )
    template = voice_items[0]
    required_fields = ("Serif", "Frame", "Length")
    if any(field not in template for field in required_fields):
        raise ValueError(
            "テンプレートの音声アイテムに必要な項目がありません。"
            "YMM4で作成した音声アイテムを含むプロジェクトを使ってください"
        )
    segments = script_segments(content)
    if not segments:
        raise ValueError("台本に読み上げる文章がありません")

    generated_items: list[dict[str, Any]] = []
    frame = 0
    for segment in segments:
        duration = max(
            len(segment) / EXPERIMENTAL_CHARACTERS_PER_SECOND,
            0.5,
        )
        length = max(1, round(duration * EXPERIMENTAL_FRAMES_PER_SECOND))
        item = copy.deepcopy(template)
        item["Serif"] = segment
        item["Frame"] = frame
        item["Length"] = length
        if "Hatsuon" in item:
            item["Hatsuon"] = segment
        if "VoiceCache" in item:
            item["VoiceCache"] = ""
        if isinstance(item.get("VoiceLength"), str):
            item["VoiceLength"] = f"00:00:{duration:.3f}"
        generated_items.append(item)
        frame += length

    new_items: list[Any] = []
    inserted = False
    for item in items:
        if isinstance(item, dict) and "VoiceItem" in str(item.get("$type", "")):
            if not inserted:
                new_items.extend(generated_items)
                inserted = True
        else:
            new_items.append(item)
    timeline["Items"] = new_items
    return json.dumps(project, ensure_ascii=False, indent=2).encode("utf-8-sig")
