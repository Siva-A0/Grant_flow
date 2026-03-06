"""
database.py
-----------
Handles SQLite database initialization and table creation.
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "grant_ai.db")


def get_connection():
    """Return a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # enables dict-like row access
    return conn


def init_db():
    """Create all required tables if they don't exist."""
    conn = get_connection()
    cursor = conn.cursor()

    # Users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Organizations table (knowledge base)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS organizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            org_name TEXT,
            contact_first_name TEXT,
            contact_last_name TEXT,
            contact_title TEXT,
            contact_email TEXT,
            org_type TEXT,
            sector TEXT,
            location TEXT,
            team_size INTEGER,
            mission TEXT,
            project_description TEXT,
            annual_budget REAL,
            website TEXT,
            founded_year INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Lightweight migration for existing DBs created before contact fields.
    cursor.execute("PRAGMA table_info(organizations)")
    existing_cols = {row["name"] for row in cursor.fetchall()}
    required_cols = {
        "contact_first_name": "TEXT",
        "contact_last_name": "TEXT",
        "contact_title": "TEXT",
        "contact_email": "TEXT",
    }
    for col, col_type in required_cols.items():
        if col not in existing_cols:
            cursor.execute(f"ALTER TABLE organizations ADD COLUMN {col} {col_type}")

    # Grants table (cached from JSON, extended with metadata)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grants (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            sector TEXT,
            eligible_orgs TEXT,  -- JSON list stored as string
            location TEXT,
            max_funding REAL,
            deadline TEXT,
            description TEXT,
            grant_url TEXT
        )
    """)

    conn.commit()
    conn.close()
    print("[DB] Database initialized successfully.")


if __name__ == "__main__":
    init_db()
