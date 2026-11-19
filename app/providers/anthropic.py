import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class AnthropicError(RuntimeError):
    """Raised when the Anthropic API cannot fulfill a generation request."""


class AnthropicProvider:
    provider_kind = "cloud"

    def __init__(
        self,
        api_key: str,
        model: str = "claude-haiku-5-5",
        timeout_seconds: int = 120,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate_text(self, prompt: str, max_tokens: int = 1024) -> str:
        if not self.api_key:
            raise AnthropicError(
                "Anthropic APIキーが設定されていません。.envにANTHROPIC_API_KEYを設定してください"
            )

        request = Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(
                {
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ).encode("utf-8"),
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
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
            raise AnthropicError(f"Anthropic APIエラー ({exc.code}): {detail[:500]}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise AnthropicError(
                "Anthropic APIに接続できません。ネットワークを確認してください"
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AnthropicError("Anthropic APIから不正なJSON応答が返されました") from exc

        if not isinstance(data, dict):
            raise AnthropicError("Anthropic API応答が不正です")
        content = data.get("content")
        if not isinstance(content, list):
            raise AnthropicError("Anthropic API応答に生成結果がありません")
        text = "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        ).strip()
        if not text:
            raise AnthropicError("Anthropic APIから空の生成結果が返されました")
        return text

    def generate_with_web_search(
        self,
        prompt: str,
        max_tokens: int = 4096,
        max_searches: int = 5,
    ) -> dict[str, object]:
        if not self.api_key:
            raise AnthropicError(
                "Anthropic APIキーが設定されていません。.envにANTHROPIC_API_KEYを設定してください"
            )

        messages: list[dict[str, object]] = [{"role": "user", "content": prompt}]
        content_blocks: list[object] = []
        usage: dict[str, object] = {}
        for _ in range(4):
            data = self._send_message(
                {
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "messages": messages,
                    "tools": [
                        {
                            "type": "web_search_20250305",
                            "name": "web_search",
                            "max_uses": max_searches,
                        }
                    ],
                }
            )
            response_content = data.get("content")
            if not isinstance(response_content, list):
                raise AnthropicError("Anthropic API応答に生成結果がありません")
            content_blocks.extend(response_content)
            response_usage = data.get("usage")
            if isinstance(response_usage, dict):
                usage = response_usage
            if data.get("stop_reason") != "pause_turn":
                break
            messages.append({"role": "assistant", "content": response_content})
        else:
            raise AnthropicError("Web検索の継続回数が上限を超えました")

        search_requests = 0
        server_tool_use = usage.get("server_tool_use")
        if isinstance(server_tool_use, dict):
            count = server_tool_use.get("web_search_requests")
            if isinstance(count, int):
                search_requests = count
        sources = _extract_search_sources(content_blocks)
        if search_requests == 0:
            raise AnthropicError(
                "ClaudeがWeb検索を実行しませんでした。時間をおいて再試行してください"
            )
        if not sources:
            raise AnthropicError(
                "Web検索結果の出典を取得できませんでした。検索結果を確認できる条件で再試行してください"
            )
        final_text = next(
            (
                block["text"].strip()
                for block in reversed(content_blocks)
                if isinstance(block, dict)
                and block.get("type") == "text"
                and isinstance(block.get("text"), str)
                and block["text"].strip()
            ),
            "",
        )
        if not final_text:
            raise AnthropicError("Anthropic APIから空の生成結果が返されました")
        return {
            "text": final_text,
            "sources": sources,
            "search_requests": search_requests,
        }

    def _send_message(self, payload: dict[str, object]) -> dict[str, object]:
        request = Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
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
            raise AnthropicError(f"Anthropic APIエラー ({exc.code}): {detail[:500]}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise AnthropicError(
                "Anthropic APIに接続できません。ネットワークを確認してください"
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AnthropicError("Anthropic APIから不正なJSON応答が返されました") from exc
        if not isinstance(data, dict):
            raise AnthropicError("Anthropic API応答が不正です")
        return data


def _extract_search_sources(content_blocks: list[object]) -> list[dict[str, str]]:
    sources: dict[str, dict[str, str]] = {}
    for block in content_blocks:
        if not isinstance(block, dict):
            continue
        candidates: list[object] = []
        if block.get("type") == "web_search_tool_result":
            result_content = block.get("content")
            if isinstance(result_content, list):
                candidates.extend(result_content)
        elif block.get("type") == "text":
            citations = block.get("citations")
            if isinstance(citations, list):
                candidates.extend(citations)
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            url = candidate.get("url")
            title = candidate.get("title")
            if (
                isinstance(url, str)
                and url.startswith("https://")
                and isinstance(title, str)
            ):
                sources.setdefault(url, {"url": url, "title": title})
    return list(sources.values())
