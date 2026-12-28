"""SQLite connection helpers."""
import os
import sqlite3

from flask import current_app, g

import config


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")      # SQLite keeps this off by default
    return db


def get_db():
    """One connection for each request."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path):
    """Create all the tables. Any old data is removed."""
    db = connect(path)
    with open(os.path.join(config.BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    return db
