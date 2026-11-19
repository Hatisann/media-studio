import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from app.config import settings


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS channels (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  genre TEXT NOT NULL,
  video_format TEXT NOT NULL CHECK(video_format IN ('long', 'short')),
  theme TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS scripts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
  content TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS character_assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  expression TEXT NOT NULL UNIQUE,
  file_path TEXT NOT NULL UNIQUE,
  original_filename TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS gemini_pronunciation_responses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  model TEXT NOT NULL,
  response BLOB NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  authors TEXT NOT NULL DEFAULT '',
  publication_year INTEGER,
  doi TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  source_type TEXT NOT NULL DEFAULT 'paper',
  notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS media_assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  asset_type TEXT NOT NULL,
  file_path TEXT NOT NULL,
  original_filename TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audio_assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  media_asset_id INTEGER NOT NULL UNIQUE REFERENCES media_assets(id) ON DELETE CASCADE,
  format TEXT NOT NULL DEFAULT 'wav',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS video_exports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  file_path TEXT NOT NULL,
  video_format TEXT NOT NULL CHECK(video_format IN ('long', 'short')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS video_visual_plans (
  id TEXT PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  script_hash TEXT NOT NULL,
  plan_json TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS video_export_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_export_id INTEGER NOT NULL REFERENCES video_exports(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  artist TEXT NOT NULL,
  license_name TEXT NOT NULL,
  license_url TEXT NOT NULL,
  source_url TEXT NOT NULL,
  attribution TEXT NOT NULL DEFAULT '',
  UNIQUE(video_export_id, source_url)
);
"""

DEFAULT_CHANNELS = (
    (
        "上中里",
        "分野：心理学・精神医学・神経科学・認知科学・発達科学\n"
        "方針：学術研究や科学的根拠に基づき、人間の心と脳の仕組みを解説します。\n"
        "制作で重視：論文情報、研究デザイン・結果、図解を記録し、医学的な誇張や"
        "研究結果から導けない因果関係の主張を避けます。",
        "心理学・神経科学",
    ),
    (
        "王子",
        "分野：大学受験・高校受験・数学・物理・化学・英語・教育科学\n"
        "方針：暗記だけでなく、定義・原理・証明・論理的な理解を重視します。\n"
        "制作で重視：数式・図形・グラフ、問題と解答、段階的な解説、教科・単元・難易度。",
        "受験・教育",
    ),
    (
        "東十条",
        "分野：気象学・地学・地理学・大気科学・気候科学\n"
        "方針：観測データ・理論・解析資料に基づき、地球上の自然現象を解説します。\n"
        "制作で重視：気象衛星画像、天気図・数値予報、地図・地形図・地質図、"
        "時系列画像・アニメーション、グラフ・データ可視化素材。",
        "気象・地学",
    ),
)


def initialize_database(path: Path | None = None) -> None:
    db_path = path or settings.database_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as connection:
        connection.executescript(SCHEMA)
        for name, description, legacy_description in DEFAULT_CHANNELS:
            row = connection.execute(
                "SELECT description FROM channels WHERE name = ?", (name,)
            ).fetchone()
            if row is None:
                connection.execute(
                    "INSERT INTO channels(name, description) VALUES (?, ?)",
                    (name, description),
                )
            elif row[0] in ("", legacy_description):
                connection.execute(
                    "UPDATE channels SET description = ? WHERE name = ?",
                    (description, name),
                )


@contextmanager
def get_connection(path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    db_path = path or settings.database_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
    finally:
        connection.close()
