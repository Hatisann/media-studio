import pytest

from tools.upload_youtube_video import build_request_body


def test_build_request_body_private_unlisted_public():
    body = build_request_body(
        "微分講義",
        "東大レベルの微分講義",
        ["数学", "微分"],
        "27",
        "private",
    )
    assert body["snippet"]["title"] == "微分講義"
    assert body["status"]["privacyStatus"] == "private"
    assert body["status"]["selfDeclaredMadeForKids"] is False


def test_build_request_body_rejects_invalid_privacy():
    with pytest.raises(ValueError):
        build_request_body("title", "", [], "27", "draft")
