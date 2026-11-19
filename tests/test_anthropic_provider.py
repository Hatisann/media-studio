import io
import json
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import Request

import pytest

from app.providers.anthropic import AnthropicError, AnthropicProvider


def test_generate_text_uses_messages_api():
    response = io.BytesIO(
        json.dumps(
            {
                "content": [
                    {"type": "thinking", "thinking": "private reasoning"},
                    {"type": "text", "text": "凍雨\nとうう"},
                ]
            }
        ).encode()
    )
    with patch("app.providers.anthropic.urlopen", return_value=response) as urlopen:
        result = AnthropicProvider(
            "test-api-key",
            model="claude-haiku-5-5",
            timeout_seconds=30,
        ).generate_text("prompt", max_tokens=4096)

    request = urlopen.call_args.args[0]
    assert isinstance(request, Request)
    assert request.full_url == "https://api.anthropic.com/v1/messages"
    assert request.get_header("X-api-key") == "test-api-key"
    assert request.get_header("Anthropic-version") == "2023-06-01"
    assert json.loads(request.data) == {
        "model": "claude-haiku-5-5",
        "max_tokens": 4096,
        "messages": [{"role": "user", "content": "prompt"}],
    }
    assert result == "凍雨\nとうう"


def test_generate_with_web_search_returns_actual_search_sources():
    response = io.BytesIO(
        json.dumps(
            {
                "content": [
                    {
                        "type": "web_search_tool_result",
                        "content": [
                            {
                                "type": "web_search_result",
                                "url": "https://dictionary.example.jp/touu",
                                "title": "気象用語集",
                            }
                        ],
                    },
                    {
                        "type": "text",
                        "text": '{"voice_text":"とうう","changes":[]}',
                        "citations": [
                            {
                                "type": "web_search_result_location",
                                "url": "https://dictionary.example.jp/touu",
                                "title": "気象用語集",
                                "cited_text": "凍雨の読み",
                            }
                        ],
                    },
                ],
                "usage": {"server_tool_use": {"web_search_requests": 1}},
                "stop_reason": "end_turn",
            }
        ).encode()
    )
    with patch("app.providers.anthropic.urlopen", return_value=response) as urlopen:
        result = AnthropicProvider("test-api-key").generate_with_web_search(
            "Check pronunciation", max_searches=5
        )

    request = urlopen.call_args.args[0]
    payload = json.loads(request.data)
    assert payload["tools"] == [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": 5,
        }
    ]
    assert result == {
        "text": '{"voice_text":"とうう","changes":[]}',
        "sources": [
            {
                "url": "https://dictionary.example.jp/touu",
                "title": "気象用語集",
            }
        ],
        "search_requests": 1,
    }


def test_missing_api_key_is_rejected_without_request():
    with patch("app.providers.anthropic.urlopen") as urlopen:
        with pytest.raises(AnthropicError, match="ANTHROPIC_API_KEY"):
            AnthropicProvider("").generate_text("prompt")

    urlopen.assert_not_called()


def test_connection_error_is_actionable():
    with patch("app.providers.anthropic.urlopen", side_effect=URLError("offline")):
        with pytest.raises(AnthropicError, match="Anthropic APIに接続できません"):
            AnthropicProvider("test-api-key").generate_text("prompt")
