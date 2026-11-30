"""Shared paths and database credentials for the Olist analysis scripts.

Set the environment variables below before running, or create a local
`.env.json` (never commit it) with the same keys. See README for details.
"""

import json
import os
from pathlib import Path

# Project root is inferred from this file's location: scripts/ -> repo root/
BASE = Path(__file__).resolve().parent.parent

# Raw CSVs go in data/ ; generated tables and checks go in output_local/
RAW = BASE / "data"
OUT = BASE / "output_local"

# MySQL client path: set OLIST_MYSQL to your mysql.exe, or keep the default
# (works on most Linux/macOS installs and Windows MySQL added to PATH).
MYSQL = os.environ.get("OLIST_MYSQL", "mysql")

# Database credentials come from environment, never hardcoded.
DB_USER = os.environ.get("OLIST_DB_USER", "root")
DB_PASSWORD = os.environ.get("OLIST_DB_PASSWORD", "")
DB_HOST = os.environ.get("OLIST_DB_HOST", "127.0.0.1")
DB_PORT = os.environ.get("OLIST_DB_PORT", "3306")
DB_NAME = os.environ.get("OLIST_DB_NAME", "olist_independent")

# Optional local override (git-ignored)
_env_path = BASE / ".env.json"
if _env_path.exists():
    _cfg = json.loads(_env_path.read_text(encoding="utf-8"))
    globals().update({k: v for k, v in _cfg.items() if k in (
        "MYSQL", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_NAME")})
