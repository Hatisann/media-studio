import io
import json
import wave
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

from app.providers.voicevox import VoiceVoxProvider, _join_wav_files, _split_utterances


def make_wav(frames: int = 20) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * frames)
    return buffer.getvalue()


def test_finds_nurse_robo_styles():
    response = io.BytesIO(
        json.dumps(
            [
                {
                    "name": "ナースロボ＿タイプＴ",
                    "styles": [{"name": "ノーマル", "id": 47}],
                },
                {"name": "春日部つむぎ", "styles": [{"name": "ノーマル", "id": 8}]},
            ],
            ensure_ascii=False,
        ).encode()
    )
    with patch("app.providers.voicevox.urlopen", return_value=response):
        styles = VoiceVoxProvider("http://127.0.0.1:50021").list_nurse_robo_styles()

    assert styles == [{"speaker_id": 47, "name": "ノーマル"}]


def test_synthesize_uses_audio_query_then_synthesis():
    wav_response = io.BytesIO(make_wav())
    query_response = io.BytesIO(json.dumps({"accent_phrases": []}).encode())
    with patch(
        "app.providers.voicevox.urlopen",
        side_effect=[query_response, wav_response],
    ) as urlopen:
        result = VoiceVoxProvider("http://127.0.0.1:50021").synthesize("こんにちは。", 47)

    query_request = urlopen.call_args_list[0].args[0]
    synthesis_request = urlopen.call_args_list[1].args[0]
    assert isinstance(query_request, Request)
    assert urlparse(query_request.full_url).path == "/audio_query"
    assert parse_qs(urlparse(query_request.full_url).query) == {
        "text": ["こんにちは。"],
        "speaker": ["47"],
    }
    assert isinstance(synthesis_request, Request)
    assert urlparse(synthesis_request.full_url).path == "/synthesis"
    assert parse_qs(urlparse(synthesis_request.full_url).query) == {"speaker": ["47"]}
    assert json.loads(synthesis_request.data) == {
        "accent_phrases": [],
        "speedScale": 1.3,
        "pitchScale": -0.04,
        "intonationScale": 1.68,
        "volumeScale": 1.0,
    }
    assert result == make_wav()


def test_synthesize_applies_requested_speed():
    responses = [
        io.BytesIO(json.dumps({"accent_phrases": []}).encode()),
        io.BytesIO(make_wav()),
    ]
    with patch("app.providers.voicevox.urlopen", side_effect=responses) as urlopen:
        VoiceVoxProvider("http://127.0.0.1:50021").synthesize(
            "こんにちは。", 47, speed_scale=1.35
        )

    synthesis_request = urlopen.call_args_list[1].args[0]
    query = json.loads(synthesis_request.data)
    assert query["speedScale"] == 1.35


def test_analyze_pronunciation_returns_voicevox_mora_and_accent():
    query = {
        "kana": "トウウ。",
        "accent_phrases": [
            {
                "moras": [{"text": "ト", "pitch": 5.2}, {"text": "ウ", "pitch": 4.1}],
                "accent": 1,
                "pause_mora": {"text": "、"},
                "is_interrogative": False,
            }
        ],
    }
    response = io.BytesIO(json.dumps(query, ensure_ascii=False).encode())
    with patch("app.providers.voicevox.urlopen", return_value=response):
        result = VoiceVoxProvider("http://127.0.0.1:50021").analyze_pronunciation(
            "**凍雨**", 47
        )

    assert result == [
        {
            "text": "凍雨",
            "kana": "トウウ。",
            "accent_phrases": [
                {
                    "moras": [
                        {"text": "ト", "pitch": 5.2},
                        {"text": "ウ", "pitch": 4.1},
                    ],
                    "accent": 1,
                    "pause_mora": "、",
                    "is_interrogative": False,
                }
            ],
        }
    ]


def test_long_script_splits_and_wav_parts_are_joined_with_pause():
    script = "あ" * 200 + "。次の文。"
    utterances = _split_utterances(script)
    assert all(len(text) <= 200 for text in utterances)
    assert "".join(utterances) == script
    assert not utterances[1].startswith("。")

    multiline = _split_utterances("あ" * 150 + "\n" + "い" * 50 + "。次")
    assert all(len(text) <= 200 for text in multiline)
    assert not multiline[1].startswith("。")

    merged = _join_wav_files([make_wav(), make_wav()])
    with wave.open(io.BytesIO(merged), "rb") as wav:
        assert wav.getframerate() == 24000
        assert wav.getnframes() == 40 + int(24000 * 0.18)


def test_synthesize_script_with_settings_splits_long_text_and_preserves_settings():
    responses = []
    for _ in range(2):
        responses.extend(
            [
                io.BytesIO(json.dumps({"accent_phrases": []}).encode()),
                io.BytesIO(make_wav()),
            ]
        )
    text = "あ" * 250
    with patch("app.providers.voicevox.urlopen", side_effect=responses) as urlopen:
        result = VoiceVoxProvider("http://127.0.0.1:50021").synthesize_script_with_settings(
            text,
            47,
            speed_scale=1.3,
            pitch_scale=-0.04,
            intonation_scale=1.68,
            volume_scale=1.0,
        )

    spoken_texts = [
        parse_qs(urlparse(call.args[0].full_url).query)["text"][0]
        for call in urlopen.call_args_list
        if urlparse(call.args[0].full_url).path == "/audio_query"
    ]
    assert "".join(spoken_texts) == text
    assert all(len(part) <= 200 for part in spoken_texts)
    synthesis_requests = [
        call.args[0]
        for call in urlopen.call_args_list
        if urlparse(call.args[0].full_url).path == "/synthesis"
    ]
    assert len(synthesis_requests) == 2
    assert all(
        json.loads(request.data)
        == {
            "accent_phrases": [],
            "speedScale": 1.3,
            "pitchScale": -0.04,
            "intonationScale": 1.68,
            "volumeScale": 1.0,
        }
        for request in synthesis_requests
    )
    with wave.open(io.BytesIO(result), "rb") as wav:
        assert wav.getnframes() == 40 + int(24000 * 0.18)


def test_asterisks_are_removed_without_inserting_an_emphasis_pause():
    responses = [
        io.BytesIO(json.dumps({"accent_phrases": []}).encode()),
        io.BytesIO(make_wav()),
    ]
    with patch("app.providers.voicevox.urlopen", side_effect=responses) as urlopen:
        result = VoiceVoxProvider("http://127.0.0.1:50021").synthesize_script(
            "これは**強調語**です。", 47
        )

    spoken_texts = [
        parse_qs(urlparse(call.args[0].full_url).query)["text"][0]
        for call in urlopen.call_args_list
        if urlparse(call.args[0].full_url).path == "/audio_query"
    ]
    assert spoken_texts == ["これは強調語です。"]
    with wave.open(io.BytesIO(result), "rb") as wav:
        assert wav.getnframes() == 20


def test_expression_directives_are_not_spoken():
    responses = [
        io.BytesIO(json.dumps({"accent_phrases": []}).encode()),
        io.BytesIO(make_wav()),
    ]
    with patch("app.providers.voicevox.urlopen", side_effect=responses) as urlopen:
        VoiceVoxProvider("http://127.0.0.1:50021").synthesize_script(
            "[[表情:通常]]こんにちは。[[表情:笑顔]]うれしいですね。", 47
        )

    spoken_texts = [
        parse_qs(urlparse(call.args[0].full_url).query)["text"][0]
        for call in urlopen.call_args_list
        if urlparse(call.args[0].full_url).path == "/audio_query"
    ]
    assert spoken_texts == ["こんにちは。うれしいですね。"]
