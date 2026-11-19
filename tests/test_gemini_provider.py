import io
import json
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import Request

import pytest

from app.providers.gemini import GeminiError, GeminiProvider


def test_generate_text_uses_generate_content_api_and_extracts_text():
    response = io.BytesIO(
        json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Draft from Gemini"},
                                {"text": "Second paragraph"},
                            ]
                        }
                    }
                ]
            }
        ).encode()
    )
    with patch("app.providers.gemini.urlopen", return_value=response) as urlopen:
        result = GeminiProvider(
            "test-api-key",
            model="gemini-4-hydrogen",
            timeout_seconds=30,
        ).generate_text("prompt", max_tokens=2000)

    request = urlopen.call_args.args[0]
    payload = json.loads(request.data)
    assert isinstance(request, Request)
    assert request.full_url == (
        "https://generativelanguage.googleapis.com/v1beta/"
        "models/gemini-4-hydrogen:generateContent"
    )
    assert request.get_header("X-goog-api-key") == "test-api-key"
    assert payload == {
        "contents": [{"parts": [{"text": "prompt"}]}],
        "generationConfig": {"maxOutputTokens": 2000},
    }
    assert urlopen.call_args.kwargs["timeout"] == 30
    assert result == "Draft from Gemini\nSecond paragraph"


def test_connection_error_is_actionable():
    with patch("app.providers.gemini.urlopen", side_effect=URLError("offline")):
        with pytest.raises(GeminiError, match="Gemini APIに接続できません"):
            GeminiProvider("test-api-key").generate_text("prompt")


@pytest.mark.parametrize("error", [TimeoutError("timeout"), URLError(TimeoutError("timeout"))])
def test_timeout_is_distinguished_from_network_error(error):
    with patch("app.providers.gemini.urlopen", side_effect=error):
        with pytest.raises(GeminiError, match="600秒以内に完了しませんでした"):
            GeminiProvider("test-api-key", timeout_seconds=600).generate_text("prompt")


def test_missing_api_key_is_rejected_without_request():
    with patch("app.providers.gemini.urlopen") as urlopen:
        with pytest.raises(GeminiError, match="GEMINI_API_KEY"):
            GeminiProvider("").generate_text("prompt")

    urlopen.assert_not_called()


def test_empty_generation_response_is_reported():
    response = io.BytesIO(json.dumps({"candidates": []}).encode())
    with patch("app.providers.gemini.urlopen", return_value=response):
        with pytest.raises(GeminiError, match="空の生成結果"):
            GeminiProvider("test-api-key").generate_text("prompt")


def test_search_grounding_extracts_sources_queries_and_suggestions():
    response = io.BytesIO(json.dumps({
        "candidates": [{
            "content": {"parts": [{"text": '{"voice_text":"とうう","changes":[]}'}]},
            "groundingMetadata": {
                "webSearchQueries": ["凍雨 読み"],
                "groundingChunks": [{"web": {"uri": "https://example.org/", "title": "辞書"}}],
                "searchEntryPoint": {"renderedContent": "<div>Google search</div>"},
            },
        }],
    }).encode())
    with patch("app.providers.gemini.urlopen", return_value=response) as urlopen:
        result = GeminiProvider("test-api-key").generate_with_web_search(
            "prompt", response_schema={"type": "object", "properties": {"voice_text": {"type": "string"}}}
        )
    payload = json.loads(urlopen.call_args.args[0].data)
    assert payload["tools"] == [{"google_search": {}}]
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert payload["generationConfig"]["responseJsonSchema"] == {
        "type": "object",
        "properties": {"voice_text": {"type": "string"}},
    }
    assert result == {
        "text": '{"voice_text":"とうう","changes":[]}',
        "sources": [{"url": "https://example.org/", "title": "辞書"}],
        "search_queries": ["凍雨 読み"],
        "search_suggestions": "<div>Google search</div>",
        "search_warning": None,
    }


def test_search_without_grounding_returns_warning_with_result():
    response = io.BytesIO(json.dumps({
        "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
    }).encode())
    with patch("app.providers.gemini.urlopen", return_value=response):
        result = GeminiProvider("test-api-key").generate_with_web_search("prompt")
    assert result["text"] == "{}"
    assert result["search_queries"] == []
    assert result["sources"] == []
    assert "検索の実施を確認できません" in result["search_warning"]


def test_search_can_be_disabled_without_adding_search_tool():
    response = io.BytesIO(json.dumps({
        "candidates": [{"content": {"parts": [{"text": '{"changes":[]}'}]}}],
    }).encode())
    with patch("app.providers.gemini.urlopen", return_value=response) as urlopen:
        result = GeminiProvider("test-api-key").generate_with_web_search(
            "prompt",
            web_search=False,
        )

    payload = json.loads(urlopen.call_args.args[0].data)
    assert "tools" not in payload
    assert result["search_queries"] == []
    assert result["sources"] == []
    assert "Google検索は使用していません" in result["search_warning"]


def test_incomplete_grounding_preserves_available_metadata_and_warns():
    response = io.BytesIO(json.dumps({
        "candidates": [{
            "content": {"parts": [{"text": "{}"}]},
            "groundingMetadata": {"webSearchQueries": ["test"]},
        }],
    }).encode())
    with patch("app.providers.gemini.urlopen", return_value=response):
        result = GeminiProvider("test-api-key").generate_with_web_search("prompt")
    assert result["search_queries"] == ["test"]
    assert result["sources"] == []
    assert "検索出典がありません" in result["search_warning"]
    assert "検索候補がありません" in result["search_warning"]


def test_truncated_result_is_rejected():
    response = io.BytesIO(json.dumps({
        "candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "partial"}]}}],
    }).encode())
    with patch("app.providers.gemini.urlopen", return_value=response):
        with pytest.raises(GeminiError, match="入力内容を短くして"):
            GeminiProvider("test-api-key").generate_text("prompt")


def test_response_save_failure_is_reported():
    response = io.BytesIO(b'{"candidates": []}')
    def fail_save(raw):
        assert raw == b'{"candidates": []}'
        raise GeminiError("保存に失敗")

    with patch("app.providers.gemini.urlopen", return_value=response):
        with pytest.raises(GeminiError, match="保存に失敗"):
            GeminiProvider("test-api-key").generate_with_web_search(
                "prompt", on_response=fail_save
            )
