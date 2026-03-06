"""
eligibility_checker.py
-----------------------
Checks whether an organization profile meets the basic eligibility
criteria for a specific grant. Returns a structured result dict.
"""

from models import get_all_grants


def _normalize(text: str) -> str:
    return (text or "").strip().lower()


def check_eligibility(grant_id: int, profile: dict) -> dict:
    """
    Check if the organization profile meets the eligibility requirements
    for the given grant.

    Returns:
        {
            "eligible": bool,
            "confidence": float (0.0 – 1.0),
            "reason": str
        }
    """
    grants = get_all_grants()
    grant = next((g for g in grants if g["id"] == int(grant_id)), None)

    if not grant:
        return {"eligible": False, "confidence": 0.0, "reason": "Grant not found."}

    matched_criteria = 0
    total_criteria = 3
    reasons = []

    # ── 1. Sector match ───────────────────────────────────────────
    if _normalize(grant.get("sector")) == _normalize(profile.get("sector")):
        matched_criteria += 1
        reasons.append("sector matches")
    else:
        reasons.append("sector mismatch")

    # ── 2. Location match ─────────────────────────────────────────
    grant_loc = _normalize(grant.get("location", ""))
    profile_loc = _normalize(profile.get("location", ""))
    if grant_loc == "global" or grant_loc == profile_loc:
        matched_criteria += 1
        reasons.append("location is eligible")
    else:
        reasons.append("location not covered")

    # ── 3. Org-type match ─────────────────────────────────────────
    eligible_orgs = [_normalize(o) for o in (grant.get("eligible_orgs") or [])]
    if _normalize(profile.get("org_type")) in eligible_orgs:
        matched_criteria += 1
        reasons.append("org type is eligible")
    else:
        reasons.append("org type not eligible")

    confidence = round(matched_criteria / total_criteria, 2)
    eligible = confidence >= 0.67  # at least 2/3 criteria must match

    reason_str = ", ".join(reasons).capitalize()
    return {
        "eligible": eligible,
        "confidence": confidence,
        "reason": reason_str + ".",
        "grant_name": grant.get("name"),
        "criteria_matched": matched_criteria,
        "total_criteria": total_criteria,
    }
