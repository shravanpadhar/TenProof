"""Shared by the evaluation scripts. These run on Kaggle with the owner role."""
import json
import os
import subprocess
from pathlib import Path

from tenproof import db as database
from tenproof.config import settings

HERE = Path(__file__).parent


def open_owner_db():
    if not settings().database_url:
        raise SystemExit("Set DATABASE_URL (owner role).")
    return database.connect(settings().database_url)


def git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return os.getenv("GIT_SHA", "unknown")


def record(db, kind, model, metrics, cases):
    db.conn.execute("""INSERT INTO eval_runs (kind, git_sha, model, metrics, cases)
                       VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)""",
                    (kind, git_sha(), model, json.dumps(metrics), json.dumps(cases)))
