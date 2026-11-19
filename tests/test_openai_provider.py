import io
import json
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import Request

import pytest

from app.providers.openai import OpenAIError, OpenAIProvider


def test_generate_text_uses_responses_api_and_extracts_text():
    response = io.BytesIO(
        json.dumps(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Draft from Luna"}],
                    }
                ]
            }
        ).encode()
    )
    with patch("app.providers.openai.urlopen", return_value=response) as urlopen:
        result = OpenAIProvider(
            "test-api-key",
            model="gpt-6-luna",
            timeout_seconds=30,
        ).generate_text("prompt", max_tokens=2000)

    request = urlopen.call_args.args[0]
    payload = json.loads(request.data)
    assert isinstance(request, Request)
    assert request.full_url == "https://api.openai.com/v1/responses"
    assert request.get_header("Authorization") == "Bearer test-api-key"
    assert payload == {
        "model": "gpt-6-luna",
        "input": "prompt",
        "max_output_tokens": 2000,
    }
    assert result == "Draft from Luna"


def test_connection_error_is_actionable():
    with patch("app.providers.openai.urlopen", side_effect=URLError("offline")):
        with pytest.raises(OpenAIError, match="OpenAI APIに接続できません"):
            OpenAIProvider("test-api-key").generate_text("prompt")


def test_missing_api_key_is_rejected_without_request():
    with patch("app.providers.openai.urlopen") as urlopen:
        with pytest.raises(OpenAIError, match="OPENAI_API_KEY"):
            OpenAIProvider("").generate_text("prompt")

    urlopen.assert_not_called()
