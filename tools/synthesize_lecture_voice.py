import argparse
import json
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.providers.voicevox import (
    INTONATION_SCALE,
    PITCH_SCALE,
    SPEECH_RATE,
    VOLUME_SCALE,
    VoiceVoxProvider,
)

DEFAULT_SPEAKER_ID = 47


def wav_duration_seconds(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wav:
        return wav.getnframes() / float(wav.getframerate())


def make_silence(path: Path, duration_seconds: float, template_path: Path) -> None:
    with wave.open(str(template_path), "rb") as template:
        params = template.getparams()
    frame_count = max(1, round(duration_seconds * params.framerate))
    with wave.open(str(path), "wb") as output:
        output.setparams(params)
        output.writeframes(b"\0" * (frame_count * params.sampwidth * params.nchannels))


def join_wav_files(paths: list[Path], output_path: Path) -> float:
    if not paths:
        raise ValueError("合成するWAVがありません")

    with wave.open(str(paths[0]), "rb") as first:
        params = first.getparams()

    with wave.open(str(output_path), "wb") as output:
        output.setparams(params)
        for path in paths:
            with wave.open(str(path), "rb") as source:
                if source.getparams()[:3] != params[:3]:
                    raise ValueError(f"WAV形式が統一されていません: {path}")
                output.writeframes(source.readframes(source.getnframes()))

    return wav_duration_seconds(output_path)


def synthesize_lecture(
    lecture_path: Path,
    *,
    base_url: str,
    speaker_id: int,
    force: bool = False,
) -> dict[str, object]:
    lecture_path = lecture_path.resolve()
    lecture = json.loads(lecture_path.read_text(encoding="utf-8"))
    voice_dir = lecture_path.parent / "voice"
    plan_path = voice_dir / "reading-plan.json"
    if not plan_path.is_file():
        raise FileNotFoundError(
            f"{plan_path} がありません。まず prepare_lecture_voice.py を実行してください"
        )

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    scene_plans = plan.get("scenes")
    if not isinstance(scene_plans, list):
        raise ValueError("reading-plan.jsonのscenesが配列ではありません")

    scenes = lecture.get("remotion", {}).get("scenes")
    if not isinstance(scenes, list) or len(scenes) != len(scene_plans):
        raise ValueError("reading-plan.jsonとlecture.jsonのシーン数が一致しません")

    scenes_dir = voice_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    public_scenes_dir = (
        Path(__file__).resolve().parents[1]
        / "remotion"
        / "public"
        / "voice"
        / lecture_path.parent.name
        / "scenes"
    )
    public_scenes_dir.mkdir(parents=True, exist_ok=True)
    provider = VoiceVoxProvider(base_url)
    segments: list[Path] = []
    total_seconds = 0.0

    for scene_index, scene_plan in enumerate(scene_plans):
        if not isinstance(scene_plan, dict):
            continue
        index = int(scene_plan["index"])
        reading_text = str(
            scene_plan.get("reading_text")
            or scene_plan.get("narration")
            or ""
        ).strip()
        if not reading_text:
            raise ValueError(f"シーン{index}のreading_textが空です")

        wav_data = provider.synthesize_script_with_settings(
            reading_text,
            speaker_id,
            speed_scale=float(scene_plan.get("speed_scale", SPEECH_RATE)),
            pitch_scale=float(scene_plan.get("pitch_scale", PITCH_SCALE)),
            intonation_scale=float(scene_plan.get("intonation_scale", INTONATION_SCALE)),
            volume_scale=float(scene_plan.get("volume_scale", VOLUME_SCALE)),
        )
        raw_path = scenes_dir / f"{index:03d}-raw.wav"
        raw_path.write_bytes(wav_data)

        pause_seconds = max(0.0, float(scene_plan.get("pause_before_seconds", 0.18)))
        scene_path = scenes_dir / f"{index:03d}.wav"
        if pause_seconds > 0:
            silence_path = scenes_dir / f"{index:03d}-pause.wav"
            make_silence(silence_path, pause_seconds, raw_path)
            join_wav_files([silence_path, raw_path], scene_path)
            silence_path.unlink(missing_ok=True)
            raw_path.unlink(missing_ok=True)
        else:
            raw_path.replace(scene_path)

        duration = wav_duration_seconds(scene_path)
        total_seconds += duration
        public_scene_path = public_scenes_dir / scene_path.name
        public_scene_path.write_bytes(scene_path.read_bytes())
        scenes[scene_index]["voicevox"] = {
            "audio_file": (
                f"voice/{lecture_path.parent.name}/scenes/{scene_path.name}"
            ),
            "duration_seconds": round(duration, 6),
            "speaker_id": speaker_id,
            "speed_scale": float(scene_plan.get("speed_scale", SPEECH_RATE)),
            "pause_before_seconds": pause_seconds,
        }
        segments.append(scene_path)

    full_path = voice_dir / "full.wav"
    join_wav_files(segments, full_path)
    measured_full = wav_duration_seconds(full_path)
    lecture["remotion"]["fps"] = int(lecture["remotion"].get("fps", 30))
    lecture["remotion"]["duration_seconds"] = round(measured_full, 6)
    plan["status"] = "synthesized"
    plan["speaker_id"] = speaker_id
    plan["full_audio"] = "voice/full.wav"
    plan["duration_seconds"] = round(measured_full, 6)

    lecture_path.write_text(
        json.dumps(lecture, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    plan_path.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (voice_dir / "manifest.json").write_text(
        json.dumps(
            {
                "status": "synthesized",
                "full_audio": "full.wav",
                "duration_seconds": round(measured_full, 6),
                "scene_count": len(segments),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "duration_seconds": round(measured_full, 6),
        "scene_count": len(segments),
        "full_audio": str(full_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="読み計画をVOICEVOXで合成し、講義JSONへ実尺を反映する",
    )
    parser.add_argument("lecture_json")
    parser.add_argument("--speaker-id", type=int, default=DEFAULT_SPEAKER_ID)
    parser.add_argument("--voicevox-url", default="http://127.0.0.1:50021")
    args = parser.parse_args()

    result = synthesize_lecture(
        Path(args.lecture_json),
        base_url=args.voicevox_url,
        speaker_id=args.speaker_id,
    )
    print(
        f"Synthesized {result['scene_count']} scenes: "
        f"{result['duration_seconds']} seconds -> {result['full_audio']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
