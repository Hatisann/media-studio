import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OpenAIError(RuntimeError):
    """Raised when the OpenAI API cannot fulfill a generation request."""


class OpenAIProvider:
    provider_kind = "cloud"

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-6-luna",
        timeout_seconds: int = 120,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate_text(self, prompt: str, max_tokens: int = 1024) -> str:
        if not self.api_key:
            raise OpenAIError("OpenAI APIキーが設定されていません。.envにOPENAI_API_KEYを設定してください")

        request = Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(
                {
                    "model": self.model,
                    "input": prompt,
                    "max_output_tokens": max_tokens,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                error_data = json.loads(exc.read().decode("utf-8", errors="replace"))
                message = error_data.get("error", {}).get("message")
            except (AttributeError, json.JSONDecodeError):
                message = None
            detail = message if isinstance(message, str) else "応答を確認できませんでした"
            raise OpenAIError(f"OpenAI APIエラー ({exc.code}): {detail[:500]}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise OpenAIError("OpenAI APIに接続できません。ネットワークを確認してください") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OpenAIError("OpenAI APIから不正なJSON応答が返されました") from exc

        if not isinstance(data, dict):
            raise OpenAIError("OpenAI API応答が不正です")
        output = data.get("output")
        if not isinstance(output, list):
            raise OpenAIError("OpenAI API応答に生成結果がありません")
        text = "\n".join(
            content["text"]
            for item in output
            if isinstance(item, dict) and item.get("type") == "message"
            for content in item.get("content", [])
            if isinstance(content, dict)
            and content.get("type") == "output_text"
            and isinstance(content.get("text"), str)
        ).strip()
        if not text:
            raise OpenAIError("OpenAI APIから空の生成結果が返されました")
        return text
