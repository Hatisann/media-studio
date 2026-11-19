import io
import json
import math
import re
import ssl
from dataclasses import asdict, dataclass
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, UnidentifiedImageError

from app.providers.stock_video import (
    COMMONS_VIDEO_MIME_TYPES,
    MAX_VIDEO_BYTES,
    StockVideo,
    VideoProviderError,
)


COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
ALLOWED_LICENSES = {
    "cc-by-3.0",
    "cc-by-sa-3.0",
    "cc-by-4.0",
    "cc-by-sa-4.0",
    "cc0",
    "pd",
}
ALLOWED_VIDEO_LICENSES = ALLOWED_LICENSES | {
    "cc-by-3.0",
    "cc-by-sa-3.0",
}
MAX_API_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000


class WikimediaError(VideoProviderError):
    """Raised when Wikimedia Commons cannot provide a safe, usable asset."""


@dataclass(frozen=True)
class CommonsFile:
    title: str
    page_url: str
    thumbnail_url: str
    license_id: str
    license_name: str
    license_url: str
    artist: str
    attribution: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def _is_https_host(url: str, host: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname == host
        and parsed.username is None
        and parsed.password is None
    )


def _is_https_image_host(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in {"thumb.wikimedia.org", "upload.wikimedia.org"}
        and parsed.username is None
        and parsed.password is None
    )


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        if (
            parsed.scheme != "https"
            or parsed.hostname
            not in {
                "commons.wikimedia.org",
                "thumb.wikimedia.org",
                "upload.wikimedia.org",
            }
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise WikimediaError("Wikimedia Commonsから許可されていない転送先が返されました")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class WikimediaProvider:
    source = "commons"
    source_name = "Wikimedia Commons"

    def __init__(self, timeout_seconds: int = 20) -> None:
        self.timeout_seconds = timeout_seconds
        self._opener = build_opener(_SafeRedirectHandler())

    def search_images(self, query: str, limit: int = 2) -> list[CommonsFile]:
        query = query.strip()
        if not query or len(query) > 120:
            raise WikimediaError("Wikimedia Commonsの画像検索語は1〜120文字で指定してください")
        if not 1 <= limit <= 5:
            raise WikimediaError("画像検索の件数が不正です")
        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrlimit": "30",
            "gsrsearch": query,
            "maxlag": "5",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime",
            "iiurlwidth": "1280",
            "format": "json",
            "formatversion": "2",
        }
        data = self._get_json(params)
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list):
            raise WikimediaError("Wikimedia Commonsの検索結果が不正です")

        results: list[CommonsFile] = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            candidate = self._parse_page(page)
            if candidate is not None:
                results.append(candidate)
                if len(results) >= limit:
                    break
        return results

    def search_videos(
        self,
        query: str,
        limit: int = 3,
        orientation: str = "landscape",
    ) -> list[StockVideo]:
        query = query.strip()
        if not query or len(query) > 120:
            raise WikimediaError("Wikimedia Commonsの検索語は1〜120文字で指定してください")
        if not 1 <= limit <= 5 or orientation not in {"landscape", "portrait"}:
            raise WikimediaError("動画検索の条件が不正です")

        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrlimit": "20",
            "gsrsearch": f"{query} filetype:video",
            "maxlag": "5",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime|size",
            "iiurlwidth": "640",
            "format": "json",
            "formatversion": "2",
        }
        data = self._get_json(params)
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list):
            raise WikimediaError("Wikimedia Commonsの動画検索結果が不正です")

        results: list[StockVideo] = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            candidate = self._parse_video_page(page)
            if candidate is not None:
                results.append(candidate)
        target_ratio = 9 / 16 if orientation == "portrait" else 16 / 9
        results.sort(
            key=lambda video: abs(
                math.log((video.width / video.height) / target_ratio)
            )
        )
        return results[:limit]

    def download_video(self, video: StockVideo, destination: Path) -> None:
        if (
            video.source != "commons"
            or not _is_https_host(video.video_url, "upload.wikimedia.org")
        ):
            raise WikimediaError("動画のダウンロード先がWikimedia Commonsではありません")
        request = Request(
            video.video_url,
            headers={"User-Agent": "AI-Media-Studio/1.0 (local video-generation tool)"},
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                if not _is_https_host(response.geturl(), "upload.wikimedia.org"):
                    raise WikimediaError("Wikimedia動画の転送先が不正です")
                content_type = response.headers.get("Content-Type", "").lower().split(";", 1)[0]
                if (
                    not content_type.startswith("video/")
                    and content_type not in {"application/ogg", "application/octet-stream"}
                ):
                    raise WikimediaError("Wikimedia Commonsから動画以外のデータが返されました")
                video_data = response.read(MAX_VIDEO_BYTES + 1)
        except WikimediaError:
            raise
        except HTTPError as exc:
            raise WikimediaError(
                f"Wikimedia Commonsの動画取得に失敗しました (HTTP {exc.code})"
            ) from exc
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise WikimediaError(
                    "Wikimedia CommonsのTLS証明書を検証できません。"
                    "PCの日時、証明書ストア、ネットワークプロキシを確認してください"
                ) from exc
            raise WikimediaError("Wikimedia Commonsから動画をダウンロードできませんでした") from exc
        except (TimeoutError, OSError) as exc:
            raise WikimediaError("Wikimedia Commonsから動画をダウンロードできませんでした") from exc

        if len(video_data) > MAX_VIDEO_BYTES:
            raise WikimediaError("動画ファイルが100 MBの上限を超えています")
        if not self._has_expected_video_signature(video_data, video.mime_type):
            raise WikimediaError("Wikimedia Commonsから有効な動画ファイルが返されませんでした")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(video_data)

    def get_file(self, title: str) -> CommonsFile:
        if not title.startswith("File:") or len(title) > 256:
            raise WikimediaError("Wikimedia Commonsのファイル名が不正です")
        params = {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime",
            "iiurlwidth": "1280",
            "maxlag": "5",
            "format": "json",
            "formatversion": "2",
        }
        data = self._get_json(params)
        pages = data.get("query", {}).get("pages", [])
        if isinstance(pages, list):
            for page in pages:
                if isinstance(page, dict):
                    candidate = self._parse_page(page)
                    if candidate is not None:
                        return candidate
        raise WikimediaError("選択した画像のライセンスを確認できませんでした。候補を作り直してください")

    def download_image(self, image: CommonsFile, destination: Path) -> None:
        if not _is_https_image_host(image.thumbnail_url):
            raise WikimediaError("画像のダウンロード先がWikimedia Commonsではありません")
        request = Request(
            image.thumbnail_url,
            headers={"User-Agent": "AI-Media-Studio/1.0 (local video-generation tool)"},
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                if not _is_https_image_host(response.geturl()):
                    raise WikimediaError("Wikimedia画像の転送先が不正です")
                if not response.headers.get("Content-Type", "").lower().startswith("image/"):
                    raise WikimediaError("Wikimedia Commonsから画像以外のデータが返されました")
                image_data = response.read(MAX_IMAGE_BYTES + 1)
        except WikimediaError:
            raise
        except HTTPError as exc:
            raise WikimediaError(f"Wikimedia Commonsの画像取得に失敗しました (HTTP {exc.code})") from exc
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise WikimediaError(
                    "Wikimedia CommonsのTLS証明書を検証できません。"
                    "PCの日時、証明書ストア、ネットワークプロキシを確認してください"
                ) from exc
            raise WikimediaError("Wikimedia Commonsから画像をダウンロードできませんでした") from exc
        except (TimeoutError, OSError) as exc:
            raise WikimediaError("Wikimedia Commonsから画像をダウンロードできませんでした") from exc

        if len(image_data) > MAX_IMAGE_BYTES:
            raise WikimediaError("画像ファイルがサイズ上限を超えています")
        try:
            with Image.open(io.BytesIO(image_data)) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise WikimediaError("画像の解像度が上限を超えています")
                source.seek(0)
                normalized = source.convert("RGB")
        except WikimediaError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise WikimediaError("Wikimedia Commonsから有効な画像を取得できませんでした") from exc
        destination.parent.mkdir(parents=True, exist_ok=True)
        normalized.save(destination, format="JPEG", quality=90)

    def _get_json(self, params: dict[str, str]) -> dict:
        request = Request(
            f"{COMMONS_API_URL}?{urlencode(params)}",
            headers={
                "User-Agent": "AI-Media-Studio/1.0 (local video-generation tool)",
                "Accept": "application/json",
            },
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                if not _is_https_host(response.geturl(), "commons.wikimedia.org"):
                    raise WikimediaError("Wikimedia Commons APIの転送先が不正です")
                response_data = response.read(MAX_API_RESPONSE_BYTES + 1)
        except WikimediaError:
            raise
        except HTTPError as exc:
            raise WikimediaError(f"Wikimedia Commons APIエラー (HTTP {exc.code})") from exc
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise WikimediaError(
                    "Wikimedia CommonsのTLS証明書を検証できません。"
                    "PCの日時、証明書ストア、ネットワークプロキシを確認してください"
                ) from exc
            raise WikimediaError("Wikimedia Commons APIに接続できませんでした") from exc
        except (TimeoutError, OSError) as exc:
            raise WikimediaError("Wikimedia Commons APIに接続できませんでした") from exc
        if len(response_data) > MAX_API_RESPONSE_BYTES:
            raise WikimediaError("Wikimedia Commons APIの応答がサイズ上限を超えています")
        try:
            data = json.loads(response_data)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WikimediaError("Wikimedia Commons APIから不正な応答が返されました") from exc
        if not isinstance(data, dict):
            raise WikimediaError("Wikimedia Commons APIの応答が不正です")
        return data

    @staticmethod
    def _parse_page(page: dict) -> CommonsFile | None:
        imageinfo = page.get("imageinfo")
        if not isinstance(imageinfo, list) or not imageinfo or not isinstance(imageinfo[0], dict):
            return None
        info = imageinfo[0]
        metadata = info.get("extmetadata")
        if not isinstance(metadata, dict):
            return None
        mime_type = info.get("mime")
        if not isinstance(mime_type, str) or not mime_type.startswith("image/"):
            return None
        license_id = WikimediaProvider._metadata_value(metadata, "License").lower()
        if license_id not in ALLOWED_LICENSES:
            return None
        thumbnail_url = info.get("thumburl")
        page_url = info.get("descriptionurl")
        title = page.get("title")
        if (
            not isinstance(title, str)
            or not title.startswith("File:")
            or not isinstance(thumbnail_url, str)
            or len(thumbnail_url) > 2000
            or not _is_https_image_host(thumbnail_url)
            or not isinstance(page_url, str)
            or len(page_url) > 2000
            or not _is_https_host(page_url, "commons.wikimedia.org")
            or len(title) > 256
        ):
            return None

        license_name = WikimediaProvider._metadata_value(metadata, "LicenseShortName")[:100]
        license_url = WikimediaProvider._metadata_value(metadata, "LicenseUrl")[:500]
        artist = WikimediaProvider._metadata_value(metadata, "Artist")[:160]
        attribution = WikimediaProvider._metadata_value(metadata, "Attribution")[:500]
        if not license_name or not license_url.startswith("https://"):
            return None
        return CommonsFile(
            title=title,
            page_url=page_url,
            thumbnail_url=thumbnail_url,
            license_id=license_id,
            license_name=license_name,
            license_url=license_url,
            artist=artist or "作者情報なし",
            attribution=attribution,
        )

    @staticmethod
    def _parse_video_page(page: dict) -> StockVideo | None:
        imageinfo = page.get("imageinfo")
        if not isinstance(imageinfo, list) or not imageinfo or not isinstance(imageinfo[0], dict):
            return None
        info = imageinfo[0]
        metadata = info.get("extmetadata")
        if not isinstance(metadata, dict):
            return None
        license_id = WikimediaProvider._metadata_value(metadata, "License").lower()
        mime_type = info.get("mime")
        if license_id not in ALLOWED_VIDEO_LICENSES or mime_type not in COMMONS_VIDEO_MIME_TYPES:
            return None

        title = page.get("title")
        page_url = info.get("descriptionurl")
        video_url = info.get("url")
        preview_url = info.get("thumburl")
        duration = info.get("duration")
        size = info.get("size")
        width = info.get("width")
        height = info.get("height")
        page_id = page.get("pageid")
        if (
            not isinstance(page_id, int)
            or page_id < 1
            or not isinstance(title, str)
            or not title.startswith("File:")
            or len(title) > 512
            or not isinstance(page_url, str)
            or len(page_url) > 2000
            or not _is_https_host(page_url, "commons.wikimedia.org")
            or not isinstance(video_url, str)
            or len(video_url) > 4000
            or not _is_https_host(video_url, "upload.wikimedia.org")
            or not isinstance(preview_url, str)
            or len(preview_url) > 4000
            or not _is_https_host(preview_url, "thumb.wikimedia.org")
            or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration < 1
            or not isinstance(size, int)
            or size < 1
            or size > MAX_VIDEO_BYTES
            or not isinstance(width, int)
            or width < 1
            or not isinstance(height, int)
            or height < 1
        ):
            return None

        license_name = WikimediaProvider._metadata_value(metadata, "LicenseShortName")[:100]
        license_url = WikimediaProvider._metadata_value(metadata, "LicenseUrl")[:500]
        creator = WikimediaProvider._metadata_value(metadata, "Artist")[:160]
        if (
            not license_name
            or not license_url.startswith("https://")
            or not creator
        ):
            return None
        candidate = StockVideo(
            video_id=page_id,
            page_url=page_url,
            preview_url=preview_url,
            video_url=video_url,
            duration_seconds=max(1, round(duration)),
            creator=creator,
            creator_url=page_url,
            width=width,
            height=height,
            source="commons",
            title=title.removeprefix("File:"),
            license_name=license_name,
            license_url=license_url,
            mime_type=mime_type,
            file_extension=COMMONS_VIDEO_MIME_TYPES[mime_type],
        )
        try:
            return StockVideo.from_dict(candidate.as_dict())
        except VideoProviderError:
            return None

    @staticmethod
    def _has_expected_video_signature(video_data: bytes, mime_type: str) -> bool:
        if mime_type == "video/mp4":
            return len(video_data) >= 12 and video_data[4:8] == b"ftyp"
        if mime_type == "video/webm":
            return video_data.startswith(b"\x1a\x45\xdf\xa3")
        if mime_type in {"application/ogg", "video/ogg"}:
            return video_data.startswith(b"OggS")
        if mime_type == "video/mpeg":
            return b"\x00\x00\x01" in video_data[:8]
        return False

    @staticmethod
    def _metadata_value(metadata: dict, key: str) -> str:
        value = metadata.get(key)
        if not isinstance(value, dict) or not isinstance(value.get("value"), str):
            return ""
        plain = re.sub(r"<[^>]*>", " ", value["value"])
        return " ".join(unescape(plain).split())
