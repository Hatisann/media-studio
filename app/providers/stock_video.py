from dataclasses import asdict, dataclass
from urllib.parse import urlparse


PEXELS_LICENSE_URL = "https://www.pexels.com/license/"
MAX_VIDEO_BYTES = 100 * 1024 * 1024
PEXELS_VIDEO_HOSTS = {
    "videos.pexels.com",
    "player.vimeo.com",
    "vod-progressive.akamaized.net",
    "vod-adaptive.akamaized.net",
    "vod-progressive-ak.vimeocdn.com",
    "vod-adaptive-ak.vimeocdn.com",
}
COMMONS_VIDEO_MIME_TYPES = {
    "application/ogg": "ogv",
    "video/mp4": "mp4",
    "video/mpeg": "mpg",
    "video/ogg": "ogv",
    "video/webm": "webm",
}


class VideoProviderError(RuntimeError):
    """Raised when a stock video provider cannot provide a safe usable video."""


def _is_https_url(url: str, hosts: set[str]) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in hosts
        and parsed.username is None
        and parsed.password is None
    )


@dataclass(frozen=True)
class StockVideo:
    video_id: int
    page_url: str
    preview_url: str
    video_url: str
    duration_seconds: int
    creator: str
    creator_url: str
    width: int
    height: int
    source: str = "pexels"
    title: str = ""
    license_name: str = "Pexels License"
    license_url: str = PEXELS_LICENSE_URL
    mime_type: str = "video/mp4"
    file_extension: str = "mp4"

    @property
    def source_name(self) -> str:
        return "Pexels" if self.source == "pexels" else "Wikimedia Commons"

    @property
    def attribution(self) -> str:
        if self.source == "pexels":
            return f"Video by {self.creator} on Pexels"
        return (
            f"{self.title[:40]} · {self.creator[:40]} · "
            f"{self.license_name} · Wikimedia Commons"
        )

    def as_dict(self) -> dict[str, int | str]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: object) -> "StockVideo":
        if not isinstance(data, dict):
            raise VideoProviderError("保存された動画素材情報が不正です")
        try:
            video = cls(
                video_id=data["video_id"],
                page_url=data["page_url"],
                preview_url=data["preview_url"],
                video_url=data["video_url"],
                duration_seconds=data["duration_seconds"],
                creator=data["creator"],
                creator_url=data["creator_url"],
                width=data["width"],
                height=data["height"],
                source=data.get("source", "pexels"),
                title=data.get("title", ""),
                license_name=data.get("license_name", "Pexels License"),
                license_url=data.get("license_url", PEXELS_LICENSE_URL),
                mime_type=data.get("mime_type", "video/mp4"),
                file_extension=data.get("file_extension", "mp4"),
            )
        except (KeyError, TypeError) as exc:
            raise VideoProviderError("保存された動画素材情報が不正です") from exc

        common_fields_valid = (
            isinstance(video.video_id, int)
            and isinstance(video.duration_seconds, int)
            and isinstance(video.width, int)
            and isinstance(video.height, int)
            and video.duration_seconds >= 1
            and video.width >= 1
            and video.height >= 1
            and isinstance(video.creator, str)
            and bool(video.creator.strip())
            and isinstance(video.page_url, str)
            and isinstance(video.preview_url, str)
            and isinstance(video.video_url, str)
            and isinstance(video.creator_url, str)
            and isinstance(video.title, str)
            and isinstance(video.license_name, str)
            and bool(video.license_name.strip())
            and isinstance(video.license_url, str)
            and isinstance(video.mime_type, str)
            and isinstance(video.file_extension, str)
        )
        if not common_fields_valid:
            raise VideoProviderError("保存された動画素材情報が不正です")

        if video.source == "pexels":
            valid_source = (
                _is_https_url(video.page_url, {"www.pexels.com"})
                and _is_https_url(video.preview_url, {"images.pexels.com"})
                and _is_https_url(video.video_url, PEXELS_VIDEO_HOSTS)
                and _is_https_url(video.creator_url, {"www.pexels.com"})
                and video.mime_type == "video/mp4"
                and video.file_extension == "mp4"
                and video.license_url == PEXELS_LICENSE_URL
            )
        elif video.source == "commons":
            valid_source = (
                _is_https_url(video.page_url, {"commons.wikimedia.org"})
                and _is_https_url(
                    video.preview_url,
                    {"thumb.wikimedia.org", "upload.wikimedia.org"},
                )
                and _is_https_url(video.video_url, {"upload.wikimedia.org"})
                and _is_https_url(video.creator_url, {"commons.wikimedia.org"})
                and video.mime_type in COMMONS_VIDEO_MIME_TYPES
                and video.file_extension == COMMONS_VIDEO_MIME_TYPES.get(video.mime_type)
                and _is_https_url(
                    video.license_url,
                    {
                        "creativecommons.org",
                        "commons.wikimedia.org",
                        "www.gnu.org",
                    },
                )
            )
        else:
            valid_source = False

        if not valid_source:
            raise VideoProviderError("保存された動画素材の出典またはURLが不正です")
        return video

