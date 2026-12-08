"""Helpers for the Day 3 analysis: load named SQL queries and run them against the SQLite database."""
import os
import re
import sqlite3

import pandas as pd

DB = os.path.join("data", "processed", "duka.db")
SQL_FILE = os.path.join("sql", "queries.sql")


def load_queries(path=SQL_FILE):
    """Read sql/queries.sql and return {name: sql_text}. Each query starts with '-- name: <id>'."""
    text = open(path, encoding="utf-8").read()
    parts = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.M)
    return {parts[k]: parts[k + 1].strip() for k in range(1, len(parts), 2)}


def run(name, db=DB):
    """Run one named query and return a DataFrame."""
    with sqlite3.connect(db) as con:
        return pd.read_sql(load_queries()[name], con)
