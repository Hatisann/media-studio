from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def build_request_body(title: str, description: str, tags: list[str], category_id: str,
                      privacy_status: str) -> dict:
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("privacy_statusはprivate、unlisted、publicのいずれかです")
    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }


def authorize(client_secrets_file: Path, token_file: Path):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError(
            "YouTube OAuth dependenciesがありません。"
            "pip install -r requirements.txt を実行してください"
        ) from exc

    credentials = None
    if token_file.is_file():
        credentials = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        granted_scopes = set(credentials.scopes or [])
        if not set(SCOPES).issubset(granted_scopes):
            credentials = None

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            if not client_secrets_file.is_file():
                raise FileNotFoundError(
                    f"OAuthクライアントJSONがありません: {client_secrets_file}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(client_secrets_file),
                SCOPES,
            )
            credentials = flow.run_local_server(
                port=0,
                open_browser=True,
                prompt="consent",
            )

        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(
            credentials.to_json(),
            encoding="utf-8",
        )

    return credentials


def upload_video(
    video_file: Path,
    *,
    client_secrets_file: Path,
    token_file: Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str,
    privacy_status: str,
    expected_channel_id: str | None = None,
) -> dict:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "YouTube OAuth dependenciesがありません。"
            "pip install -r requirements.txt を実行してください"
        ) from exc

    if not video_file.is_file():
        raise FileNotFoundError(f"動画ファイルがありません: {video_file}")

    credentials = authorize(client_secrets_file, token_file)
    youtube = build("youtube", "v3", credentials=credentials)

    channel_response = youtube.channels().list(
        part="id,snippet",
        mine=True,
    ).execute()
    channels = channel_response.get("items", [])
    if not channels:
        raise RuntimeError("認証アカウントにYouTubeチャンネルがありません")

    channel = channels[0]
    actual_channel_id = channel["id"]
    if expected_channel_id and actual_channel_id != expected_channel_id:
        raise RuntimeError(
            "YouTubeチャンネルが一致しません。"
            f" 期待={expected_channel_id} 実際={actual_channel_id}"
        )

    body = build_request_body(
        title,
        description,
        tags,
        category_id,
        privacy_status,
    )
    media = MediaFileUpload(
        str(video_file),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                print(
                    f"Uploaded {status.progress() * 100:.1f}% "
                    f"({channel['snippet'].get('title', actual_channel_id)})"
                )
        except HttpError as exc:
            raise RuntimeError(f"YouTubeアップロードに失敗しました: {exc}") from exc

    response["channelId"] = actual_channel_id
    return response


def resolve_from_root(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="YouTube Data API videos.insertで非公開MP4をアップロードする",
    )
    parser.add_argument("video_file", nargs="?")
    parser.add_argument("--title", default="第1章 微分")
    parser.add_argument("--description", default="")
    parser.add_argument("--tags", default="")
    parser.add_argument("--category-id", default="27")
    parser.add_argument(
        "--privacy-status",
        choices=["private", "unlisted", "public"],
        default="private",
    )
    parser.add_argument(
        "--client-secrets",
        default="data/google-client-secret.json",
    )
    parser.add_argument(
        "--token",
        default="data/youtube-oauth-token.json",
    )
    parser.add_argument(
        "--channel-id",
        default=os.getenv("YOUTUBE_CHANNEL_ID", "UCYrhO2rr4HClqAUhhS1R3_A"),
    )
    parser.add_argument(
        "--authorize-only",
        action="store_true",
        help="動画をアップロードせずOAuth認証とチャンネル確認だけを行う",
    )
    args = parser.parse_args()

    client_secrets_file = resolve_from_root(
        os.getenv(
            "YOUTUBE_CLIENT_SECRETS_FILE",
            args.client_secrets,
        )
    )
    token_file = resolve_from_root(
        os.getenv(
            "YOUTUBE_OAUTH_TOKEN_FILE",
            args.token,
        )
    )

    if args.authorize_only:
        credentials = authorize(client_secrets_file, token_file)
        try:
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise RuntimeError("YouTube API dependenciesがありません") from exc
        youtube = build("youtube", "v3", credentials=credentials)
        response = youtube.channels().list(part="id,snippet", mine=True).execute()
        channels = response.get("items", [])
        if not channels:
            raise RuntimeError("認証アカウントにYouTubeチャンネルがありません")
        channel = channels[0]
        actual_channel_id = channel["id"]
        if args.channel_id and actual_channel_id != args.channel_id:
            raise RuntimeError(
                "YouTubeチャンネルが一致しません。"
                f" 期待={args.channel_id} 実際={actual_channel_id}"
            )
        print(
            json.dumps(
                {
                    "channelId": actual_channel_id,
                    "title": channel["snippet"].get("title"),
                    "authorized": True,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
    if not args.video_file:
        raise ValueError("video_fileを指定するか--authorize-onlyを使ってください")
    result = upload_video(
        resolve_from_root(args.video_file),
        client_secrets_file=client_secrets_file,
        token_file=token_file,
        title=args.title,
        description=args.description,
        tags=tags,
        category_id=args.category_id,
        privacy_status=args.privacy_status,
        expected_channel_id=args.channel_id,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
