"""
ai_engine.py
------------
AI engine for:
  1) field autofill generation (/autofill)
  2) RAG-based narrative answer generation (/generate_answer, /generate-answer)
"""

import hashlib
import json
import os
import re
import threading
import time
from typing import Any

import faiss
import numpy as np
from google import genai
from sentence_transformers import SentenceTransformer

from database import get_connection

# Configure Gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
# GEMINI_API_KEY="AIzaSyCKfWCApDx-34kbTsVE0hox-my0eeSp7o0"
MODEL_NAME = "gemini-2.5-flash"
_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# RAG configuration
EMBED_MODEL_NAME = "all-MiniLM-L6-v2"
TOP_K = 8
SIMILARITY_THRESHOLD = 0.20
INDEX_TTL_SECONDS = 600
INSUFFICIENT_INFO_MSG = "Insufficient information in knowledge base."

# RAG runtime state
_embedding_model: SentenceTransformer | None = None
_faiss_index: faiss.Index | None = None
_index_chunks: list[str] = []
_index_built_at: float = 0.0
_index_profile_hash: str = ""
_index_lock = threading.Lock()


def _safe_json_parse(text: str) -> list | dict | None:
    """Extract and parse the first JSON block from model output."""
    text = re.sub(r"```(?:json)?", "", text).strip().rstrip("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\[.*?\]|\{.*?\})", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except Exception:
                pass
    return None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


def _to_sentence(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _derive_acronym(text: str) -> str:
    words = re.findall(r"[A-Za-z]+", text or "")
    if not words:
        return ""
    letters = "".join(w[0].upper() for w in words[:6])
    return letters[:10]


def _get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBED_MODEL_NAME)
    return _embedding_model


def _load_json_if_exists(path: str) -> dict:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle) or {}
    except Exception:
        pass
    return {}


def _load_profiles_from_db() -> list[dict]:
    profiles: list[dict] = []
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                o.*,
                u.email AS email
            FROM organizations o
            LEFT JOIN users u ON u.id = o.user_id
            """
        )
        rows = cur.fetchall()
        conn.close()
        for row in rows:
            profiles.append(dict(row))
    except Exception:
        return []
    return profiles


def _profile_to_chunks(profile: dict, tag: str = "profile") -> list[str]:
    chunks: list[str] = []
    if not profile:
        return chunks

    org_name = _to_sentence(profile.get("org_name"))
    org_type = _to_sentence(profile.get("org_type"))
    sector = _to_sentence(profile.get("sector"))
    location = _to_sentence(profile.get("location"))
    team_size = _to_sentence(profile.get("team_size"))
    mission = _to_sentence(profile.get("mission"))
    project_description = _to_sentence(profile.get("project_description"))
    annual_budget = _to_sentence(profile.get("annual_budget"))
    website = _to_sentence(profile.get("website"))
    founded_year = _to_sentence(profile.get("founded_year"))
    email = _to_sentence(profile.get("contact_email") or profile.get("email"))
    first_name = _to_sentence(profile.get("contact_first_name"))
    last_name = _to_sentence(profile.get("contact_last_name"))
    contact_title = _to_sentence(profile.get("contact_title"))
    full_name = f"{first_name} {last_name}".strip()
    if not full_name:
        full_name = org_name

    if full_name or org_name:
        chunks.append(
            f"[{tag}] {full_name} is associated with {org_name or 'the organization'}."
        )
    if org_type or sector or location:
        chunks.append(
            f"[{tag}] {org_name or full_name} is a {org_type or 'organization'} focused on {sector or 'its domain'} based in {location or 'its operating region'}."
        )
    if mission:
        chunks.append(f"[{tag}] Goals: {mission}")
    if project_description:
        chunks.append(f"[{tag}] Experience and projects: {project_description}")
    if sector:
        chunks.append(f"[{tag}] Skills and strengths include {sector} development and execution.")
    if contact_title:
        chunks.append(f"[{tag}] Contact role: {full_name} works as {contact_title}.")
    if email:
        chunks.append(f"[{tag}] Contact email: {email}")
    if website:
        chunks.append(f"[{tag}] Website: {website}")
    if team_size:
        chunks.append(f"[{tag}] Team size: {team_size}")
    if annual_budget:
        chunks.append(f"[{tag}] Annual budget: {annual_budget}")
    if founded_year:
        chunks.append(f"[{tag}] Founded year: {founded_year}")
    if location:
        chunks.append(f"[{tag}] Education and experience context location: {location}")
    return chunks


def _collect_knowledge_chunks(profile: dict | None = None) -> list[str]:
    base_dir = os.path.dirname(__file__)
    kb_dir = os.path.abspath(os.path.join(base_dir, "..", "knowledge_base"))
    org_profile_path = os.path.join(kb_dir, "org_profile.json")
    sample_profile_path = os.path.join(kb_dir, "sample_org.json")

    chunks: list[str] = []
    if profile:
        chunks.extend(_profile_to_chunks(profile, tag="request_profile"))

    db_profiles = _load_profiles_from_db()
    for idx, db_profile in enumerate(db_profiles, start=1):
        chunks.extend(_profile_to_chunks(db_profile, tag=f"db_profile_{idx}"))

    org_json = _load_json_if_exists(org_profile_path)
    sample_json = _load_json_if_exists(sample_profile_path)
    chunks.extend(_profile_to_chunks(org_json, tag="org_profile_json"))
    chunks.extend(_profile_to_chunks(sample_json, tag="sample_profile_json"))

    deduped: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        clean = _to_sentence(chunk)
        if not clean:
            continue
        key = _normalize(clean)
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(clean)
    return deduped


def _profile_hash(profile: dict | None) -> str:
    if not profile:
        return ""
    payload = json.dumps(profile, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _index_is_stale() -> bool:
    if _faiss_index is None or not _index_chunks:
        return True
    return (time.time() - _index_built_at) > INDEX_TTL_SECONDS


def create_embeddings(text_chunks: list[str]) -> np.ndarray:
    if not text_chunks:
        return np.array([], dtype=np.float32).reshape(0, 0)
    model = _get_embedding_model()
    vectors = model.encode(text_chunks, convert_to_numpy=True)
    vectors = np.asarray(vectors, dtype=np.float32)
    faiss.normalize_L2(vectors)
    return vectors


def build_vector_index(profile: dict | None = None) -> None:
    global _faiss_index, _index_chunks, _index_built_at, _index_profile_hash
    with _index_lock:
        incoming_hash = _profile_hash(profile)
        if not _index_is_stale() and incoming_hash == _index_profile_hash:
            return

        chunks = _collect_knowledge_chunks(profile=profile)
        if not chunks:
            _faiss_index = None
            _index_chunks = []
            _index_built_at = time.time()
            _index_profile_hash = incoming_hash
            return

        vectors = create_embeddings(chunks)
        if vectors.size == 0:
            _faiss_index = None
            _index_chunks = []
            _index_built_at = time.time()
            _index_profile_hash = incoming_hash
            return

        dimension = vectors.shape[1]
        index = faiss.IndexFlatIP(dimension)
        index.add(vectors)
        _faiss_index = index
        _index_chunks = chunks
        _index_built_at = time.time()
        _index_profile_hash = incoming_hash


def retrieve_context(question: str, top_k: int = TOP_K) -> list[str]:
    query = _to_sentence(question)
    if not query:
        return []

    build_vector_index()
    if _faiss_index is None or not _index_chunks:
        return []

    q_vec = create_embeddings([query])
    if q_vec.size == 0:
        return []

    k = min(top_k, len(_index_chunks))
    scores, indices = _faiss_index.search(q_vec, k)

    results: list[str] = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(_index_chunks):
            continue
        if float(score) < SIMILARITY_THRESHOLD:
            continue
        results.append(_index_chunks[idx])
    return results


def _looks_long_form(question: str) -> bool:
    q = _normalize(question)
    return any(token in q for token in ("describe", "explain", "motivation", "experience"))


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text or ""))


def generate_answer(question: str, context_chunks: list[str]) -> str:
    if not context_chunks:
        return INSUFFICIENT_INFO_MSG
    if _client is None:
        return INSUFFICIENT_INFO_MSG

    long_form = _looks_long_form(question)
    length_instruction = (
        "Write a professional response between 100 and 150 words."
        if long_form
        else "Write a concise professional response in 1-3 sentences."
    )

    context_text = "\n".join(f"- {chunk}" for chunk in context_chunks)
    prompt = f"""You are an AI assistant filling grant or job application forms.

Use the knowledge base context to answer the question.
If the answer is not directly present, infer logically using the context.
Do not invent unsupported facts.
If the context is insufficient, output exactly: \"{INSUFFICIENT_INFO_MSG}\".

Context:
{context_text}

Question:
{question}

{length_instruction}
Generate a professional application response.
Return only the final answer text.
"""

    try:
        response = _client.models.generate_content(model=MODEL_NAME, contents=prompt)
        answer = _to_sentence(getattr(response, "text", ""))
        if not answer:
            return INSUFFICIENT_INFO_MSG

        # Force one expansion pass for long-form prompts if initial response is too short.
        if long_form and _word_count(answer) < 90:
            expand_prompt = f"""Expand this draft answer to 100-150 words.
Use only the provided context and do not invent facts.
Keep the response professional and application-ready.

Context:
{context_text}

Question:
{question}

Draft answer:
{answer}
"""
            try:
                expanded_resp = _client.models.generate_content(model=MODEL_NAME, contents=expand_prompt)
                expanded = _to_sentence(getattr(expanded_resp, "text", ""))
                if expanded and _word_count(expanded) >= 90:
                    answer = expanded
            except Exception as expand_exc:
                print(f"[AI Engine] Expansion error: {expand_exc}")

        return answer
    except Exception as exc:
        print(f"[AI Engine] RAG generation error: {exc}")
        return INSUFFICIENT_INFO_MSG


def _rule_based_value(field: str, profile: dict) -> str:
    label = _normalize(field)
    org_name = _to_sentence(profile.get("org_name"))
    mission = _to_sentence(profile.get("mission"))
    project_desc = _to_sentence(profile.get("project_description"))
    website = _to_sentence(profile.get("website"))
    email = _to_sentence(profile.get("contact_email") or profile.get("email"))
    location = _to_sentence(profile.get("location"))
    org_type = _to_sentence(profile.get("org_type"))
    contact_title = _to_sentence(profile.get("contact_title"))

    first_name = _to_sentence(profile.get("contact_first_name"))
    last_name = _to_sentence(profile.get("contact_last_name"))
    person_name = f"{first_name} {last_name}".strip()
    if not person_name:
        person_name = _to_sentence(profile.get("contact_person"))
    if not person_name:
        person_name = org_name
    if not first_name or not last_name:
        person_parts = [p for p in person_name.split() if p]
        if not first_name and person_parts:
            first_name = person_parts[0]
        if not last_name and len(person_parts) > 1:
            last_name = " ".join(person_parts[1:])

    if "first" in label and "name" in label:
        return first_name
    if label == "first":
        return first_name
    if "last" in label and "name" in label:
        return last_name
    if label == "last":
        return last_name
    if "contact person" in label or "name of contact" in label:
        return person_name
    if "title" in label and "contact" in label:
        return contact_title
    if "email" in label or "e mail" in label:
        return email
    if "website" in label or "web site" in label or "url" in label:
        return website
    if "title of the project" in label or "project title" in label:
        return project_desc[:120] if project_desc else org_name
    if "acronym" in label:
        return _derive_acronym(org_name or project_desc)
    if "mission" in label:
        return mission
    if "description" in label or "project summary" in label:
        return project_desc
    if "organization name" in label or "organisation name" in label:
        return org_name
    if "location" in label or "country" in label:
        return location
    if "organization type" in label or "organisation type" in label:
        return org_type
    if "disclaimer" in label:
        return "Yes"
    if "pic" in label or "participant identification code" in label:
        return ""
    return ""


def generate_autofill_answers(fields: list[str], profile: dict) -> list[dict]:
    """
    Given a list of form field names and an org profile, return:
    [{"field": <name>, "value": <answer>}]
    """
    profile_text = json.dumps(profile, indent=2)
    fields_text = "\n".join(f"- {f}" for f in fields)

    prompt = f"""You are an AI grant application assistant.

Your task is to generate accurate, concise answers for grant application form fields
based solely on the organization data provided.

Organization Data:
{profile_text}

Form Fields to Fill:
{fields_text}

Instructions:
- Return ONLY a valid JSON array.
- Each element must have exactly two keys: "field" and "value".
- "field" must match the field name exactly as given above.
- "value" must be a concise, factual answer derived from the organization data.
- If a field cannot be answered from the profile, use an empty string "".
- Do NOT include any explanation or markdown outside the JSON array.
"""

    try:
        if _client is not None:
            response = _client.models.generate_content(model=MODEL_NAME, contents=prompt)
            result = _safe_json_parse(getattr(response, "text", ""))
            if isinstance(result, list):
                by_field = {
                    str(item.get("field", "")): str(item.get("value", ""))
                    for item in result
                    if isinstance(item, dict)
                }
                merged = []
                for field in fields:
                    ai_value = by_field.get(field, "").strip()
                    value = ai_value or _rule_based_value(field, profile)
                    merged.append({"field": field, "value": value})
                return merged
    except Exception as exc:
        print(f"[AI Engine] Autofill error: {exc}")

    return [{"field": field, "value": _rule_based_value(field, profile)} for field in fields]


def generate_narrative_answer(question: str, profile: dict) -> str:
    """
    Existing narrative interface, now backed by RAG.
    """
    build_vector_index(profile=profile)
    context = retrieve_context(question, top_k=TOP_K)
    return generate_answer(question, context)
