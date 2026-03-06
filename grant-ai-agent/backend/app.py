"""
app.py
------
Main Flask application – defines all API endpoints.

Routes:
  POST /register         – create account
  POST /login            – authenticate
  GET  /profile          – get org profile
  POST /profile          – save org profile
  GET  /grants           – ranked grant list
  POST /eligibility      – check eligibility for a grant
  POST /autofill         – AI autofill for form fields
  POST /generate_answer  – AI narrative answer
"""

import os
import sys
import json
import hashlib
from functools import wraps

from flask import Flask, request, jsonify, session
from flask_cors import CORS

# Ensure this directory is on the path so relative imports work
sys.path.insert(0, os.path.dirname(__file__))

from database import init_db
from models import (
    create_user, get_user_by_email, get_user_by_id,
    upsert_organization, get_organization_by_user,
    seed_grants_from_json
)
from grant_engine import rank_grants
from eligibility_checker import check_eligibility
from ai_engine import generate_autofill_answers, generate_narrative_answer

# ── App setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "grant-ai-super-secret-key-2024")
CORS(app, supports_credentials=True, origins=["http://localhost:5500", "http://127.0.0.1:5500", "null"])

# ── DB + seed ─────────────────────────────────────────────────────────────────
GRANTS_JSON = os.path.join(os.path.dirname(__file__), "..", "database", "grants.json")

with app.app_context():
    init_db()
    seed_grants_from_json(os.path.abspath(GRANTS_JSON))


# ── Helpers ───────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def login_required(f):
    """Decorator: reject requests without an active session."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required."}), 401
        return f(*args, **kwargs)
    return decorated


def get_current_profile() -> dict:
    """Fetch the org profile for the logged-in user (or an empty dict)."""
    user_id = session.get("user_id")
    if not user_id:
        return {}
    profile = get_organization_by_user(user_id)
    return profile or {}


def resolve_profile_for_ai(explicit_user_id: int | None = None) -> dict:
    """
    Resolve the best available profile for AI endpoints.
    Includes org profile plus user email as additional context.
    """
    profile = {}
    user_id = session.get("user_id") or explicit_user_id
    if user_id:
        profile = get_organization_by_user(int(user_id)) or {}
        user = get_user_by_id(int(user_id))
        if user and user.get("email"):
            profile["email"] = user["email"]
    return profile


# ── Auth endpoints ────────────────────────────────────────────────────────────

@app.route("/register", methods=["POST"])
def register():
    """POST /register  { email, password }"""
    data = request.get_json(force=True)
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    if get_user_by_email(email):
        return jsonify({"error": "Email already registered."}), 409

    user_id = create_user(email, hash_password(password))
    session["user_id"] = user_id
    return jsonify({"message": "Registration successful.", "user_id": user_id}), 201


@app.route("/login", methods=["POST"])
def login():
    """POST /login  { email, password }"""
    data = request.get_json(force=True)
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = get_user_by_email(email)
    if not user or user["password"] != hash_password(password):
        return jsonify({"error": "Invalid email or password."}), 401

    session["user_id"] = user["id"]
    return jsonify({"message": "Login successful.", "user_id": user["id"]}), 200


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out."}), 200


# ── Profile endpoints ─────────────────────────────────────────────────────────

@app.route("/profile", methods=["GET"])
@login_required
def get_profile():
    """GET /profile – Return the org profile for the current user."""
    profile = get_current_profile()
    return jsonify(profile), 200


@app.route("/profile", methods=["POST"])
@login_required
def save_profile():
    """POST /profile – Save or update the org profile."""
    data = request.get_json(force=True)
    user_id = session["user_id"]
    upsert_organization(user_id, data)

    # Also write to knowledge_base as JSON snapshot
    kb_path = os.path.join(os.path.dirname(__file__), "..", "knowledge_base", "org_profile.json")
    with open(os.path.abspath(kb_path), "w") as f:
        json.dump(data, f, indent=2)

    return jsonify({"message": "Profile saved."}), 200


# ── Grant endpoints ───────────────────────────────────────────────────────────

@app.route("/grants", methods=["GET"])
@login_required
def get_grants():
    """GET /grants – Return grants ranked by compatibility with the user's profile."""
    profile = get_current_profile()
    if not profile:
        return jsonify({"error": "Please complete your organization profile first."}), 400
    ranked = rank_grants(profile)
    return jsonify(ranked), 200


@app.route("/eligibility", methods=["POST"])
@login_required
def eligibility():
    """POST /eligibility  { grant_id }"""
    data = request.get_json(force=True)
    grant_id = data.get("grant_id")
    if grant_id is None:
        return jsonify({"error": "grant_id is required."}), 400

    profile = get_current_profile()
    if not profile:
        return jsonify({"error": "Please complete your organization profile first."}), 400

    result = check_eligibility(grant_id, profile)
    return jsonify(result), 200


# ── AI endpoints ──────────────────────────────────────────────────────────────

@app.route("/autofill", methods=["POST"])
def autofill():
    """
    POST /autofill  { fields: [...], user_id?: int }
    Called by the Chrome extension. Does not require session (extension context).
    Optionally accepts user_id in body for identity resolution.
    """
    data = request.get_json(force=True)
    fields = data.get("fields", [])
    if not fields:
        return jsonify({"error": "No fields provided."}), 400

    # Resolve profile: prefer session, fall back to user_id param, else sample
    profile = resolve_profile_for_ai(data.get("user_id"))

    # Last resort: load sample org JSON
    if not profile:
        sample_path = os.path.join(
            os.path.dirname(__file__), "..", "knowledge_base", "sample_org.json"
        )
        if os.path.exists(os.path.abspath(sample_path)):
            with open(os.path.abspath(sample_path)) as f:
                profile = json.load(f)

    answers = generate_autofill_answers(fields, profile)
    return jsonify(answers), 200


@app.route("/generate_answer", methods=["POST"])
@app.route("/generate-answer", methods=["POST"])
def generate_answer():
    """
    POST /generate_answer  { question: str, user_id?: int }
    POST /generate-answer  { question: str, user_id?: int }
    Generate a narrative paragraph answer for a descriptive grant question.
    """
    data = request.get_json(force=True)
    question = data.get("question", "").strip()
    if not question:
        return jsonify({"error": "Question is required."}), 400

    profile = resolve_profile_for_ai(data.get("user_id"))

    if not profile:
        sample_path = os.path.join(
            os.path.dirname(__file__), "..", "knowledge_base", "sample_org.json"
        )
        if os.path.exists(os.path.abspath(sample_path)):
            with open(os.path.abspath(sample_path)) as f:
                profile = json.load(f)

    answer = generate_narrative_answer(question, profile)
    return jsonify({"answer": answer}), 200


# ── Health check ──────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "grant-ai-backend"}), 200


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  Grant AI Agent Backend")
    print("  Running at http://localhost:5000")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5000)
