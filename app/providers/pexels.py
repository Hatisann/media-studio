import json
import math
import ssl
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.providers.stock_video import (
    PEXELS_VIDEO_HOSTS,
    StockVideo,
    VideoProviderError,
)


PEXELS_API_URL = "https://api.pexels.com/v1/videos/search"
MAX_API_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
VIDEO_FILE_HOSTS = {"videos.pexels.com", "player.vimeo.com"}
VIDEO_REDIRECT_HOSTS = PEXELS_VIDEO_HOSTS


class PexelsError(VideoProviderError):
    """Raised when Pexels cannot provide a safe, usable video."""


PexelsVideo = StockVideo


def _is_https_host(url: str, host: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname == host
        and parsed.username is None
        and parsed.password is None
    )


def _is_https_video_host(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in VIDEO_FILE_HOSTS
        and parsed.username is None
        and parsed.password is None
    )


def _is_https_video_download_host(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in VIDEO_REDIRECT_HOSTS
        and parsed.username is None
        and parsed.password is None
    )


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        source = urlparse(req.full_url)
        parsed = urlparse(newurl)
        allowed_hosts = (
        {"api.pexels.com"}
        if source.hostname == "api.pexels.com"
        else VIDEO_REDIRECT_HOSTS
        )
        if (
            parsed.scheme != "https"
            or parsed.hostname not in allowed_hosts
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise PexelsError("Pexelsから許可されていない転送先が返されました")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class PexelsProvider:
    source = "pexels"
    source_name = "Pexels"

    def __init__(self, api_key: str, timeout_seconds: int = 20) -> None:
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self._opener = build_opener(_SafeRedirectHandler())

    def search_videos(
        self,
        query: str,
        limit: int = 3,
        orientation: str = "landscape",
    ) -> list[PexelsVideo]:
        if not self.api_key:
            raise PexelsError("Pexels APIキーが設定されていません。.envにPEXELS_API_KEYを設定してください")
        query = query.strip()
        if not query or len(query) > 120:
            raise PexelsError("Pexelsの検索語は1〜120文字で指定してください")
        if not 1 <= limit <= 5 or orientation not in {"landscape", "portrait"}:
            raise PexelsError("Pexels動画検索の条件が不正です")

        params = {
            "query": query,
            "per_page": str(limit),
            "orientation": orientation,
            "size": "medium",
        }
        request = Request(
            f"{PEXELS_API_URL}?{urlencode(params)}",
            headers={
                "Authorization": self.api_key,
                "Accept": "application/json",
                "User-Agent": "AI-Media-Studio/1.0",
            },
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                if not _is_https_host(response.geturl(), "api.pexels.com"):
                    raise PexelsError("Pexels APIの転送先が不正です")
                response_data = response.read(MAX_API_RESPONSE_BYTES + 1)
        except PexelsError:
            raise
        except HTTPError as exc:
            if exc.code == 401:
                raise PexelsError("Pexels APIキーを認証できません。PEXELS_API_KEYを確認してください") from exc
            if exc.code == 429:
                raise PexelsError("Pexels APIの検索上限に達しました。時間をおいて再試行してください") from exc
            raise PexelsError(f"Pexels APIエラー (HTTP {exc.code})") from exc
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise PexelsError("Pexels APIのTLS証明書を検証できません。VPSの日時と証明書を確認してください") from exc
            raise PexelsError("Pexels APIに接続できませんでした") from exc
        except (TimeoutError, OSError) as exc:
            raise PexelsError("Pexels APIに接続できませんでした") from exc

        if len(response_data) > MAX_API_RESPONSE_BYTES:
            raise PexelsError("Pexels APIの応答がサイズ上限を超えています")
        try:
            data = json.loads(response_data)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PexelsError("Pexels APIから不正な応答が返されました") from exc
        if not isinstance(data, dict) or not isinstance(data.get("videos"), list):
            raise PexelsError("Pexels APIの応答形式が不正です")

        results: list[PexelsVideo] = []
        for item in data["videos"]:
            if not isinstance(item, dict):
                continue
            candidate = self._parse_video(item, orientation)
            if candidate is not None:
                results.append(candidate)
        return results

    def download_video(self, video: PexelsVideo, destination: Path) -> None:
        if not _is_https_video_host(video.video_url):
            raise PexelsError("動画のダウンロード先がPexelsではありません")
        request = Request(
            video.video_url,
            headers={"User-Agent": "AI-Media-Studio/1.0"},
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                if not _is_https_video_download_host(response.geturl()):
                    raise PexelsError("Pexels動画の転送先が不正です")
                content_type = response.headers.get("Content-Type", "").lower()
                if (
                    not content_type.startswith("video/")
                    and content_type != "application/octet-stream"
                ):
                    raise PexelsError("Pexelsから動画以外のデータが返されました")
                video_data = response.read(MAX_VIDEO_BYTES + 1)
        except PexelsError:
            raise
        except HTTPError as exc:
            raise PexelsError(f"Pexels動画の取得に失敗しました (HTTP {exc.code})") from exc
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise PexelsError("Pexels動画のTLS証明書を検証できません。VPSの日時と証明書を確認してください") from exc
            raise PexelsError("Pexels動画をダウンロードできませんでした") from exc
        except (TimeoutError, OSError) as exc:
            raise PexelsError("Pexels動画をダウンロードできませんでした") from exc

        if len(video_data) > MAX_VIDEO_BYTES:
            raise PexelsError("Pexels動画が100 MBの上限を超えています")
        if len(video_data) < 12 or video_data[4:8] != b"ftyp":
            raise PexelsError("Pexelsから有効なMP4動画が返されませんでした")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(video_data)

    @staticmethod
    def _parse_video(item: dict, orientation: str) -> PexelsVideo | None:
        user = item.get("user")
        files = item.get("video_files")
        if not isinstance(user, dict) or not isinstance(files, list):
            return None

        page_url = item.get("url")
        preview_url = item.get("image")
        creator = user.get("name")
        creator_url = user.get("url")
        video_id = item.get("id")
        duration = item.get("duration")
        width = item.get("width")
        height = item.get("height")
        if (
            not isinstance(video_id, int)
            or not isinstance(duration, int)
            or duration < 1
            or not isinstance(width, int)
            or not isinstance(height, int)
            or width < 1
            or height < 1
            or not isinstance(page_url, str)
            or len(page_url) > 2000
            or not _is_https_host(page_url, "www.pexels.com")
            or not isinstance(preview_url, str)
            or len(preview_url) > 2000
            or not _is_https_host(preview_url, "images.pexels.com")
            or not isinstance(creator, str)
            or not creator.strip()
            or len(creator) > 160
            or not isinstance(creator_url, str)
            or len(creator_url) > 2000
            or not _is_https_host(creator_url, "www.pexels.com")
        ):
            return None

        valid_files = [
            file
            for file in files
            if isinstance(file, dict)
            and file.get("file_type") == "video/mp4"
            and isinstance(file.get("link"), str)
            and _is_https_video_host(file["link"])
            and isinstance(file.get("width"), int)
            and isinstance(file.get("height"), int)
            and file["width"] > 0
            and file["height"] > 0
        ]
        if not valid_files:
            return None
        target_ratio = 9 / 16 if orientation == "portrait" else 16 / 9

        def file_score(file: dict) -> tuple[float, float]:
            ratio = file["width"] / file["height"]
            area = file["width"] * file["height"]
            return abs(math.log(ratio / target_ratio)), abs(math.log(area / (1280 * 720)))

        selected_file = min(valid_files, key=file_score)
        return PexelsVideo(
            video_id=video_id,
            page_url=page_url,
            preview_url=preview_url,
            video_url=selected_file["link"],
            duration_seconds=duration,
            creator=creator.strip(),
            creator_url=creator_url,
            width=width,
            height=height,
            title=f"Pexels video {video_id}",
        )
