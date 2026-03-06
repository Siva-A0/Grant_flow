"""
grant_engine.py
---------------
Ranks grants against an organization profile using a simple
weighted scoring system (sector, location, org-type match).
"""

from models import get_all_grants


# Scoring weights
WEIGHTS = {
    "sector": 3,
    "location": 2,
    "org_type": 2,
}


def _normalize(text: str) -> str:
    return (text or "").strip().lower()


def score_grant(grant: dict, profile: dict) -> int:
    """
    Compute a compatibility score between a grant and an org profile.
    Returns an integer score (higher = better match).
    """
    score = 0

    # ── Sector match ──────────────────────────────────────────────
    if _normalize(grant.get("sector")) == _normalize(profile.get("sector")):
        score += WEIGHTS["sector"]
    elif _normalize(grant.get("sector")) in _normalize(profile.get("sector", "")):
        score += 1  # partial keyword match

    # ── Location match ────────────────────────────────────────────
    grant_loc = _normalize(grant.get("location", ""))
    profile_loc = _normalize(profile.get("location", ""))
    if grant_loc == "global":
        score += WEIGHTS["location"]  # global grants always count
    elif grant_loc == profile_loc:
        score += WEIGHTS["location"]

    # ── Org-type match ────────────────────────────────────────────
    eligible_orgs = [_normalize(o) for o in (grant.get("eligible_orgs") or [])]
    if _normalize(profile.get("org_type")) in eligible_orgs:
        score += WEIGHTS["org_type"]

    return score


def rank_grants(profile: dict) -> list[dict]:
    """
    Fetch all grants, score them against the profile, and return
    them sorted by score (descending). Attaches 'score' and
    'match_percent' fields to each grant dict.
    """
    grants = get_all_grants()
    max_possible = sum(WEIGHTS.values())

    scored = []
    for g in grants:
        s = score_grant(g, profile)
        g["score"] = s
        g["match_percent"] = round((s / max_possible) * 100)
        scored.append(g)

    # Sort: highest score first, then by deadline (soonest first)
    scored.sort(key=lambda g: (-g["score"], g.get("deadline", "")))
    return scored
