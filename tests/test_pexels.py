import json

import pytest

from app.providers.pexels import PexelsError, PexelsProvider, PexelsVideo


class FakeResponse:
    def __init__(self, body, content_type="application/json", url=None):
        self.body = body
        self.headers = {"Content-Type": content_type}
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def geturl(self):
        return self.url or "https://api.pexels.com/v1/videos/search"

    def read(self, size=-1):
        return self.body[:size]


def _video_response():
    return {
        "videos": [
            {
                "id": 321,
                "url": "https://www.pexels.com/video/rain-321/",
                "image": "https://images.pexels.com/videos/321/preview.jpeg",
                "duration": 12,
                "width": 1920,
                "height": 1080,
                "user": {
                    "name": "Rain Creator",
                    "url": "https://www.pexels.com/@raincreator/",
                },
                "video_files": [
                    {
                        "file_type": "video/mp4",
                        "width": 720,
                        "height": 1280,
                        "link": "https://videos.pexels.com/video-files/321/portrait.mp4",
                    },
                    {
                        "file_type": "video/mp4",
                        "width": 1280,
                        "height": 720,
                        "link": "https://player.vimeo.com/external/321.hd.mp4?token=example",
                    },
                    {
                        "file_type": "video/mp4",
                        "width": 1280,
                        "height": 720,
                        "link": "https://evil.example/landscape.mp4",
                    },
                ],
            }
        ]
    }


def test_pexels_search_selects_orientation_matched_file_and_limits_results():
    provider = PexelsProvider("test-key")
    requests = []

    class FakeOpener:
        def open(self, request, timeout):
            requests.append((request, timeout))
            return FakeResponse(json.dumps(_video_response()).encode())

    provider._opener = FakeOpener()
    videos = provider.search_videos("rain drops", limit=3, orientation="landscape")

    assert len(videos) == 1
    assert videos[0].video_id == 321
    assert videos[0].video_url.startswith("https://player.vimeo.com/external/321")
    request, timeout = requests[0]
    assert request.full_url.startswith("https://api.pexels.com/v1/videos/search?")
    assert request.get_header("Authorization") == "test-key"
    assert timeout == 20


def test_pexels_search_rejects_missing_api_key_without_network_request():
    with pytest.raises(PexelsError, match="PEXELS_API_KEY"):
        PexelsProvider("").search_videos("rain")


def test_pexels_download_checks_host_and_mp4_content(tmp_path):
    provider = PexelsProvider("test-key")
    video = PexelsVideo.from_dict(
        {
            "video_id": 321,
            "page_url": "https://www.pexels.com/video/rain-321/",
            "preview_url": "https://images.pexels.com/videos/321/preview.jpeg",
            "video_url": "https://player.vimeo.com/external/321.hd.mp4?token=example",
            "duration_seconds": 12,
            "creator": "Rain Creator",
            "creator_url": "https://www.pexels.com/@raincreator/",
            "width": 1920,
            "height": 1080,
        }
    )

    class FakeOpener:
        def open(self, request, timeout):
            return FakeResponse(
                b"\x00\x00\x00\x18ftypisomfake-mp4",
                content_type="video/mp4",
                url="https://vod-progressive.akamaized.net/clip.mp4",
            )

    provider._opener = FakeOpener()
    destination = tmp_path / "clip.mp4"
    provider.download_video(video, destination)
    assert destination.read_bytes().startswith(b"\x00\x00\x00\x18ftyp")

    unsafe_video = PexelsVideo(
        **{**video.as_dict(), "video_url": "https://evil.example/clip.mp4"}
    )
    with pytest.raises(PexelsError, match="ダウンロード先がPexels"):
        provider.download_video(unsafe_video, tmp_path / "unsafe.mp4")
