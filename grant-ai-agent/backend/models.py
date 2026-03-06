"""
models.py
---------
Data access layer - functions to read and write records to the database.
All functions return plain Python dicts for easy JSON serialization.
"""

import json
from database import get_connection


# ─────────────────────────────────────────────
#  User helpers
# ─────────────────────────────────────────────

def create_user(email: str, password_hash: str) -> int:
    """Insert a new user and return their id."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (email, password) VALUES (?, ?)",
        (email, password_hash)
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return user_id


def get_user_by_email(email: str) -> dict | None:
    """Fetch a user record by email."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict | None:
    """Fetch a user record by id."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ─────────────────────────────────────────────
#  Organization helpers
# ─────────────────────────────────────────────

def upsert_organization(user_id: int, data: dict) -> int:
    """Insert or update an organization profile for a user."""
    conn = get_connection()
    cur = conn.cursor()

    # Check if profile exists
    cur.execute("SELECT id FROM organizations WHERE user_id = ?", (user_id,))
    existing = cur.fetchone()

    fields = [
        "org_name", "contact_first_name", "contact_last_name", "contact_title", "contact_email",
        "org_type", "sector", "location", "team_size",
        "mission", "project_description", "annual_budget", "website", "founded_year"
    ]
    values = [data.get(f) for f in fields]

    if existing:
        set_clause = ", ".join(f"{f} = ?" for f in fields)
        cur.execute(
            f"UPDATE organizations SET {set_clause} WHERE user_id = ?",
            values + [user_id]
        )
        org_id = existing["id"]
    else:
        placeholders = ", ".join("?" * len(fields))
        cur.execute(
            f"INSERT INTO organizations (user_id, {', '.join(fields)}) VALUES (?, {placeholders})",
            [user_id] + values
        )
        org_id = cur.lastrowid

    conn.commit()
    conn.close()
    return org_id


def get_organization_by_user(user_id: int) -> dict | None:
    """Fetch the organization profile linked to a user."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM organizations WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ─────────────────────────────────────────────
#  Grant helpers
# ─────────────────────────────────────────────

def get_all_grants() -> list[dict]:
    """Fetch all grants from the database."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM grants")
    rows = cur.fetchall()
    conn.close()
    grants = []
    for row in rows:
        g = dict(row)
        # Deserialize JSON string back to list
        try:
            g["eligible_orgs"] = json.loads(g["eligible_orgs"])
        except Exception:
            g["eligible_orgs"] = []
        grants.append(g)
    return grants


def seed_grants_from_json(json_path: str):
    """Seed the grants table from a JSON file (run once at startup)."""
    import os
    if not os.path.exists(json_path):
        return

    with open(json_path, "r") as f:
        grants = json.load(f)

    conn = get_connection()
    cur = conn.cursor()
    for g in grants:
        cur.execute(
            """INSERT OR IGNORE INTO grants
               (id, name, sector, eligible_orgs, location, max_funding, deadline, description, grant_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                g.get("id"),
                g.get("name"),
                g.get("sector"),
                json.dumps(g.get("eligible_orgs", [])),
                g.get("location"),
                g.get("max_funding"),
                g.get("deadline"),
                g.get("description", ""),
                g.get("grant_url", "#")
            )
        )
    conn.commit()
    conn.close()
    print(f"[DB] Seeded {len(grants)} grants from {json_path}.")
