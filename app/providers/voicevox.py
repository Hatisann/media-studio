import json
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.exports.ymm4 import strip_nonspoken_markers


NURSE_ROBO_NAME = "ナースロボ＿タイプＴ"
MAX_UTTERANCE_LENGTH = 200
SPEECH_RATE = 1.3
PITCH_SCALE = -0.04
INTONATION_SCALE = 1.68
VOLUME_SCALE = 1.0
DEFAULT_PAUSE_SECONDS = 0.18


class VoiceVoxError(RuntimeError):
    """Raised when the local VOICEVOX engine cannot fulfill a request."""


class VoiceVoxProvider:
    def __init__(self, base_url: str, timeout_seconds: int = 600) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def list_nurse_robo_styles(self) -> list[dict[str, int | str]]:
        speakers = self._request("GET", "/speakers")
        if not isinstance(speakers, list):
            raise VoiceVoxError("VOICEVOXの話者一覧応答が不正です")

        styles: list[dict[str, int | str]] = []
        for speaker in speakers:
            if not isinstance(speaker, dict) or not isinstance(speaker.get("name"), str):
                continue
            if _normalize_speaker_name(speaker["name"]) != _normalize_speaker_name(NURSE_ROBO_NAME):
                continue
            speaker_styles = speaker.get("styles")
            if not isinstance(speaker_styles, list):
                continue
            for style in speaker_styles:
                if (
                    isinstance(style, dict)
                    and isinstance(style.get("id"), int)
                    and isinstance(style.get("name"), str)
                ):
                    styles.append(
                        {
                            "speaker_id": style["id"],
                            "name": style["name"],
                        }
                    )
        return styles

    def synthesize(
        self,
        text: str,
        speaker_id: int,
        speed_scale: float = SPEECH_RATE,
    ) -> bytes:
        query = self._create_audio_query(text, speaker_id)
        query["speedScale"] = speed_scale
        query["pitchScale"] = PITCH_SCALE
        query["intonationScale"] = INTONATION_SCALE
        query["volumeScale"] = VOLUME_SCALE
        wav_data = self._request(
            "POST",
            f"/synthesis?{urlencode({'speaker': speaker_id})}",
            query,
            raw_response=True,
        )
        if not isinstance(wav_data, bytes) or not wav_data:
            raise VoiceVoxError("VOICEVOXから音声が返されませんでした")
        return wav_data

    def synthesize_with_settings(
        self,
        text: str,
        speaker_id: int,
        *,
        speed_scale: float = SPEECH_RATE,
        pitch_scale: float = PITCH_SCALE,
        intonation_scale: float = INTONATION_SCALE,
        volume_scale: float = VOLUME_SCALE,
    ) -> bytes:
        query = self._create_audio_query(text, speaker_id)
        query["speedScale"] = speed_scale
        query["pitchScale"] = pitch_scale
        query["intonationScale"] = intonation_scale
        query["volumeScale"] = volume_scale
        wav_data = self._request(
            "POST",
            f"/synthesis?{urlencode({'speaker': speaker_id})}",
            query,
            raw_response=True,
        )
        if not isinstance(wav_data, bytes) or not wav_data:
            raise VoiceVoxError("VOICEVOXから音声が返されませんでした")
        return wav_data

    def analyze_pronunciation(
        self,
        text: str,
        speaker_id: int,
    ) -> list[dict[str, object]]:
        cleaned_text = strip_nonspoken_markers(text)
        utterances = _split_utterances(cleaned_text)
        if not utterances:
            raise VoiceVoxError("読みを解析する台本を入力してください")

        analyses = []
        for utterance in utterances:
            query = self._create_audio_query(utterance, speaker_id)
            phrases = query.get("accent_phrases")
            analyses.append(
                {
                    "text": utterance,
                    "kana": query.get("kana"),
                    "accent_phrases": _summarize_accent_phrases(phrases),
                }
            )
        return analyses

    def _create_audio_query(self, text: str, speaker_id: int) -> dict[str, object]:
        query = self._request(
            "POST",
            f"/audio_query?{urlencode({'text': text, 'speaker': speaker_id})}",
        )
        if not isinstance(query, dict):
            raise VoiceVoxError("VOICEVOXの音声クエリ応答が不正です")
        return query

    def synthesize_script(
        self,
        text: str,
        speaker_id: int,
        speed_scale: float = SPEECH_RATE,
    ) -> bytes:
        return self.synthesize_script_with_settings(
            text,
            speaker_id,
            speed_scale=speed_scale,
            pitch_scale=PITCH_SCALE,
            intonation_scale=INTONATION_SCALE,
            volume_scale=VOLUME_SCALE,
        )

    def synthesize_script_with_settings(
        self,
        text: str,
        speaker_id: int,
        *,
        speed_scale: float = SPEECH_RATE,
        pitch_scale: float = PITCH_SCALE,
        intonation_scale: float = INTONATION_SCALE,
        volume_scale: float = VOLUME_SCALE,
    ) -> bytes:
        utterances = _split_utterances(strip_nonspoken_markers(text))
        if not utterances:
            raise VoiceVoxError("音声にする台本を入力してください")

        wav_parts = [
            self.synthesize_with_settings(
                utterance,
                speaker_id,
                speed_scale=speed_scale,
                pitch_scale=pitch_scale,
                intonation_scale=intonation_scale,
                volume_scale=volume_scale,
            )
            for utterance in utterances
        ]
        if len(wav_parts) == 1:
            return wav_parts[0]
        return _join_wav_files(wav_parts)

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, object] | None = None,
        *,
        raw_response: bool = False,
    ) -> dict[str, object] | list[object] | bytes:
        encoded_body = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if encoded_body is not None else {}
        request = Request(
            f"{self.base_url}{path}",
            data=encoded_body,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                response_data = response.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise VoiceVoxError(f"VOICEVOXエンジンエラー ({exc.code}): {detail[:500]}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise VoiceVoxError(
                "VOICEVOXエンジンに接続できません。VOICEVOXを起動し、ローカルエンジンが利用可能か確認してください。"
            ) from exc

        if raw_response:
            return response_data
        try:
            data = json.loads(response_data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VoiceVoxError("VOICEVOXエンジンから不正なJSON応答が返されました") from exc
        if not isinstance(data, (dict, list)):
            raise VoiceVoxError("VOICEVOXエンジン応答が不正です")
        return data


def _normalize_speaker_name(name: str) -> str:
    return unicodedata.normalize("NFKC", name).replace("_", "").replace(" ", "").lower()


def _split_utterances(text: str) -> list[str]:
    utterances: list[str] = []
    current = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        remaining = line
        while remaining:
            available = MAX_UTTERANCE_LENGTH - len(current)
            split_at = min(len(remaining), available)
            if split_at < len(remaining):
                boundary = max(
                    remaining.rfind(mark, 0, split_at + 1)
                    for mark in ("。", "！", "？", "!", "?", "、", " ")
                )
                if boundary > 0:
                    split_at = min(boundary + 1, available)
            if (
                split_at == available
                and split_at > 1
                and split_at < len(remaining)
                and remaining[split_at] in "。、，,！？!? "
            ):
                split_at -= 1
            current = f"{current}{remaining[:split_at]}"
            remaining = remaining[split_at:].lstrip()
            if len(current) >= MAX_UTTERANCE_LENGTH or remaining:
                utterances.append(current)
                current = ""
    if current:
        utterances.append(current)
    return utterances


def _summarize_accent_phrases(phrases: object) -> list[dict[str, object]]:
    if not isinstance(phrases, list):
        raise VoiceVoxError("VOICEVOXのアクセント解析結果が不正です")

    summarized: list[dict[str, object]] = []
    for phrase in phrases:
        if not isinstance(phrase, dict):
            continue
        moras = phrase.get("moras")
        if not isinstance(moras, list):
            continue
        mora_details = [
            {
                "text": mora.get("text"),
                "pitch": mora.get("pitch"),
            }
            for mora in moras
            if isinstance(mora, dict)
        ]
        summarized.append(
            {
                "moras": mora_details,
                "accent": phrase.get("accent"),
                "pause_mora": (
                    phrase.get("pause_mora", {}).get("text")
                    if isinstance(phrase.get("pause_mora"), dict)
                    else None
                ),
                "is_interrogative": phrase.get("is_interrogative"),
            }
        )
    return summarized


def _join_wav_files(
    wav_parts: list[bytes],
    pauses_seconds: list[float] | None = None,
) -> bytes:
    import io
    import wave

    output = io.BytesIO()
    expected_format: tuple[int, int, int] | None = None
    with wave.open(output, "wb") as merged:
        for index, wav_data in enumerate(wav_parts):
            try:
                with wave.open(io.BytesIO(wav_data), "rb") as part:
                    channels = part.getnchannels()
                    sample_width = part.getsampwidth()
                    sample_rate = part.getframerate()
                    if part.getcomptype() != "NONE":
                        raise VoiceVoxError("VOICEVOXが非PCM WAVを返しました")
                    current_format = (channels, sample_width, sample_rate)
                    if expected_format is None:
                        expected_format = current_format
                        merged.setnchannels(channels)
                        merged.setsampwidth(sample_width)
                        merged.setframerate(sample_rate)
                    elif current_format != expected_format:
                        raise VoiceVoxError("VOICEVOXの音声形式が発話ごとに異なります")
                    merged.writeframes(part.readframes(part.getnframes()))
                    if index < len(wav_parts) - 1:
                        pause_seconds = (
                            pauses_seconds[index]
                            if pauses_seconds is not None
                            else DEFAULT_PAUSE_SECONDS
                        )
                        pause_frames = int(sample_rate * pause_seconds)
                        merged.writeframes(b"\0" * pause_frames * channels * sample_width)
            except (wave.Error, EOFError) as exc:
                raise VoiceVoxError("VOICEVOXから有効なPCM WAVが返されませんでした") from exc
    return output.getvalue()
