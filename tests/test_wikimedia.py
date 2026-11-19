import ssl
from urllib.error import URLError

import pytest

from app.providers.wikimedia import CommonsFile, WikimediaError, WikimediaProvider


def _page(license_id: str = "cc-by-4.0") -> dict:
    return {
        "title": "File:Sleep illustration.jpg",
        "imageinfo": [
            {
                "mime": "image/jpeg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Sleep_illustration.jpg",
                "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/example.jpg",
                "extmetadata": {
                    "License": {"value": license_id},
                    "LicenseShortName": {"value": "CC BY 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                    "Artist": {"value": '<a href="/wiki/User:Example">A &amp; B</a>'},
                    "Attribution": {"value": "A &amp; B, CC BY 4.0"},
                },
            }
        ],
    }


def test_commons_parser_accepts_allowed_license_and_sanitizes_metadata():
    result = WikimediaProvider._parse_page(_page())

    assert result is not None
    assert result.license_id == "cc-by-4.0"
    assert result.artist == "A & B"
    assert result.attribution == "A & B, CC BY 4.0"


def test_commons_parser_rejects_unapproved_license_and_external_urls():
    assert WikimediaProvider._parse_page(_page("cc-by-nc-4.0")) is None

    page = _page()
    page["imageinfo"][0]["thumburl"] = "https://example.com/image.jpg"
    assert WikimediaProvider._parse_page(page) is None


def test_search_returns_only_license_eligible_images():
    class FakeWikimediaProvider(WikimediaProvider):
        def _get_json(self, params):
            assert params["gsrsearch"] == "sleep"
            assert params["maxlag"] == "5"
            return {"query": {"pages": [_page("cc-by-nc-4.0"), _page()]}}

    results = FakeWikimediaProvider().search_images("sleep", limit=1)

    assert len(results) == 1
    assert results[0].license_id == "cc-by-4.0"


def test_search_images_includes_cc_by_sa_3_photos_and_expands_search_results():
    class FakeWikimediaProvider(WikimediaProvider):
        def _get_json(self, params):
            assert params["gsrsearch"] == "graupel"
            assert params["gsrlimit"] == "30"
            return {"query": {"pages": [_page("cc-by-sa-3.0")]}}

    results = FakeWikimediaProvider().search_images("graupel", limit=4)

    assert len(results) == 1
    assert results[0].license_id == "cc-by-sa-3.0"


def test_commons_parser_accepts_thumb_wikimedia_host():
    page = _page()
    page["imageinfo"][0]["thumburl"] = (
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/example.jpg"
    )

    assert WikimediaProvider._parse_page(page) is not None


def test_download_image_rejects_non_commons_url_before_network_access(tmp_path):
    image = CommonsFile(
        title="File:Example.jpg",
        page_url="https://commons.wikimedia.org/wiki/File:Example.jpg",
        thumbnail_url="https://example.com/image.jpg",
        license_id="cc-by-4.0",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        artist="Author",
        attribution="Author, CC BY 4.0",
    )

    with pytest.raises(WikimediaError, match="ダウンロード先"):
        WikimediaProvider().download_image(image, tmp_path / "image.jpg")


def test_commons_tls_failure_is_reported_without_disabling_verification(monkeypatch):
    provider = WikimediaProvider()

    def fail_open(request, timeout):
        assert request.full_url.startswith("https://")
        assert timeout == 20
        raise URLError(ssl.SSLCertVerificationError("expired certificate"))

    monkeypatch.setattr(provider._opener, "open", fail_open)

    with pytest.raises(WikimediaError, match="TLS証明書を検証できません"):
        provider._get_json({"action": "query"})


def _video_page(
    mime: str = "video/webm",
    license_id: str = "cc-by-sa-4.0",
) -> dict:
    return {
        "pageid": 12345,
        "title": "File:Example nature footage.webm",
        "imageinfo": [
            {
                "size": 1_000_000,
                "width": 1280,
                "height": 720,
                "duration": 12.4,
                "mime": mime,
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Example.webm",
                "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/example.jpg",
                "url": "https://upload.wikimedia.org/wikipedia/commons/example.webm",
                "extmetadata": {
                    "License": {"value": license_id},
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "LicenseUrl": {
                        "value": "https://creativecommons.org/licenses/by-sa/4.0/"
                    },
                    "Artist": {"value": '<a href="/wiki/User:Example">A &amp; B</a>'},
                },
            }
        ],
    }


def test_commons_video_search_parses_free_video_and_prefers_matching_orientation():
    class FakeWikimediaProvider(WikimediaProvider):
        def _get_json(self, params):
            assert params["gsrsearch"] == "nature footage filetype:video"
            assert params["iiprop"] == "url|extmetadata|mime|size"
            return {
                "query": {
                    "pages": [
                        _video_page(mime="application/pdf"),
                        _video_page(),
                    ]
                }
            }

    videos = FakeWikimediaProvider().search_videos("nature footage")

    assert len(videos) == 1
    assert videos[0].video_id == 12345
    assert videos[0].source == "commons"
    assert videos[0].source_name == "Wikimedia Commons"
    assert videos[0].creator == "A & B"
    assert videos[0].duration_seconds == 12
    assert videos[0].file_extension == "webm"
    assert videos[0].license_name == "CC BY-SA 4.0"


def test_commons_video_search_rejects_unlicensed_and_oversized_files():
    unlicensed = _video_page(license_id="cc-by-nc-4.0")
    oversized = _video_page()
    oversized["imageinfo"][0]["size"] = 200 * 1024 * 1024

    class FakeWikimediaProvider(WikimediaProvider):
        def _get_json(self, params):
            return {"query": {"pages": [unlicensed, oversized]}}

    assert FakeWikimediaProvider().search_videos("nature") == []


def test_commons_video_download_checks_host_and_webm_content(tmp_path):
    class FakeResponse:
        headers = {"Content-Type": "video/webm"}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def geturl(self):
            return "https://upload.wikimedia.org/wikipedia/commons/example.webm"

        def read(self, size=-1):
            return b"\x1a\x45\xdf\xa3example-video"

    provider = WikimediaProvider()
    provider._opener = type(
        "FakeOpener",
        (),
        {"open": lambda self, request, timeout: FakeResponse()},
    )()
    video = WikimediaProvider._parse_video_page(_video_page())
    assert video is not None
    destination = tmp_path / "clip.webm"
    provider.download_video(video, destination)
    assert destination.read_bytes().startswith(b"\x1a\x45\xdf\xa3")
