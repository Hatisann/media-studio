import json
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class GeminiError(RuntimeError):
    """Raised when the Gemini API cannot fulfill a generation request."""


class GeminiProvider:
    provider_kind = "cloud"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-4-hydrogen",
        timeout_seconds: int = 120,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate_text(self, prompt: str, max_tokens: int = 1024) -> str:
        data = self._generate(prompt, max_tokens, web_search=False)
        return self._extract_text(data)

    def generate_with_web_search(
        self,
        prompt: str,
        max_tokens: int = 4096,
        *,
        web_search: bool = True,
        response_schema: dict[str, object] | None = None,
        on_response: Callable[[bytes], None] | None = None,
    ) -> dict[str, object]:
        data = self._generate(
            prompt, max_tokens, web_search=web_search, response_schema=response_schema,
            on_response=on_response,
        )
        text = self._extract_text(data)
        candidates = data.get("candidates")
        candidate = candidates[0] if isinstance(candidates, list) and candidates else None
        metadata = candidate.get("groundingMetadata") if isinstance(candidate, dict) else None
        if not isinstance(metadata, dict):
            metadata = {}
        queries = metadata.get("webSearchQueries")
        chunks = metadata.get("groundingChunks")
        entry = metadata.get("searchEntryPoint")
        suggestions = entry.get("renderedContent") if isinstance(entry, dict) else None
        sources = {}
        if isinstance(chunks, list):
            for chunk in chunks:
                web = chunk.get("web") if isinstance(chunk, dict) else None
                if isinstance(web, dict):
                    url, title = web.get("uri"), web.get("title")
                    if isinstance(url, str) and url.startswith("https://") and isinstance(title, str):
                        sources[url] = {"url": url, "title": title}
        search_queries = [q for q in queries if isinstance(q, str) and q.strip()] if isinstance(queries, list) else []
        search_suggestions = suggestions if isinstance(suggestions, str) and suggestions.strip() else ""
        warnings = []
        if not web_search:
            warnings.append("Google検索は使用していません")
        elif not search_queries:
            warnings.append("Google検索の実施を確認できません")
        if web_search and not sources:
            warnings.append("検索出典がありません")
        if web_search and not search_suggestions and search_queries:
            warnings.append("Google検索候補がありません")
        return {
            "text": text,
            "sources": list(sources.values()),
            "search_queries": search_queries,
            "search_suggestions": search_suggestions,
            "search_warning": "、".join(warnings) if warnings else None,
        }

    def _generate(
        self,
        prompt: str,
        max_tokens: int,
        web_search: bool,
        *,
        response_schema: dict[str, object] | None = None,
        on_response: Callable[[bytes], None] | None = None,
    ) -> dict:
        if not self.api_key:
            raise GeminiError(
                "Gemini APIキーが設定されていません。.envにGEMINI_API_KEYを設定してください"
            )

        model = quote(self.model, safe="-._")
        generation_config: dict[str, object] = {"maxOutputTokens": max_tokens}
        if response_schema is not None:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseJsonSchema"] = response_schema
        payload: dict[str, object] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        if web_search:
            payload["tools"] = [{"google_search": {}}]
        request = Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-goog-api-key": self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                response_bytes = response.read()
        except HTTPError as exc:
            try:
                error_data = json.loads(exc.read().decode("utf-8", errors="replace"))
                message = error_data.get("error", {}).get("message")
            except (AttributeError, json.JSONDecodeError):
                message = None
            detail = message if isinstance(message, str) else "応答を確認できませんでした"
            raise GeminiError(f"Gemini APIエラー ({exc.code}): {detail[:500]}") from exc
        except (TimeoutError, URLError) as exc:
            if isinstance(exc, TimeoutError) or isinstance(exc.reason, TimeoutError):
                raise GeminiError(
                    f"Gemini APIの応答が{self.timeout_seconds}秒以内に完了しませんでした。"
                    "台本を短くするか、GEMINI_TIMEOUT_SECONDSを調整してください"
                ) from exc
            raise GeminiError(
                "Gemini APIに接続できません。ネットワークを確認してください"
            ) from exc
        except OSError as exc:
            raise GeminiError(
                "Gemini APIに接続できません。ネットワークを確認してください"
            ) from exc
        if on_response is not None:
            on_response(response_bytes)
        try:
            data = json.loads(response_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GeminiError("Gemini APIから不正なJSON応答が返されました") from exc

        if not isinstance(data, dict):
            raise GeminiError("Gemini API応答が不正です")
        return data

    @staticmethod
    def _extract_text(data: dict) -> str:
        candidates = data.get("candidates")
        if not isinstance(candidates, list):
            raise GeminiError("Gemini API応答に生成結果がありません")
        if candidates and isinstance(candidates[0], dict) and candidates[0].get("finishReason") == "MAX_TOKENS":
            raise GeminiError("Geminiの生成結果が出力上限で途中切れになりました。入力内容を短くして再実行してください")
        text = "\n".join(
            part["text"]
            for candidate in candidates
            if isinstance(candidate, dict)
            and isinstance(candidate.get("content"), dict)
            and isinstance(candidate["content"].get("parts"), list)
            for part in candidate["content"]["parts"]
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()
        if not text:
            raise GeminiError("Gemini APIから空の生成結果が返されました")
        return text
