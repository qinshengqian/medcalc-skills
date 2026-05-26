#!/usr/bin/env python3
"""
ACR/EULAR 2010 Rheumatoid Arthritis Classification Criteria Calculator

Calculates the ACR/EULAR 2010 RA classification score based on:
  - Joint involvement (0-5 points)
  - Serology - RF and/or anti-CCP (0-3 points)
  - Acute-phase reactants - ESR and/or CRP (0-1 point)
  - Symptom duration (0-1 point)

A total score >= 6 classifies the patient as having RA.
"""

import argparse
import json
import os
import re
import asyncio
from mymcp.manager import MCPManager


# ─── Small / large joint keywords ────────────────────────────────────────────
SMALL_JOINT_KEYWORDS = [
    "wrist", "mcp", "pip", "dip", "mtp", "ip of thumb",
    "metacarpophalangeal", "proximal interphalangeal",
    "distal interphalangeal", "metatarsophalangeal",
    "interphalangeal", "small joint", "small-joint",
    "hand joint", "finger joint", "toe joint",
]

LARGE_JOINT_KEYWORDS = [
    "shoulder", "elbow", "hip", "knee", "ankle",
    "large joint",
]


def classify_joints(text: str):
    """Return (has_small, has_large) from free-text description.
    Handles negation (e.g., 'no large joint effusions' should not trigger has_large).
    """
    t = text.lower()
    # Split text into sentences for negation handling
    import re as _re
    sentences = _re.split(r'[.;]\s*', t)

    has_small = False
    has_large = False
    for sent in sentences:
        # Check if this sentence is negated
        negated = bool(_re.search(r'\b(no|without|absent|negative for|denies|not|none)\b', sent))
        if negated:
            continue  # Skip negated sentences
        if any(k in sent for k in SMALL_JOINT_KEYWORDS):
            has_small = True
        if any(k in sent for k in LARGE_JOINT_KEYWORDS):
            has_large = True
    return has_small, has_large


# ─── Scoring functions ────────────────────────────────────────────────────────

def score_joint_involvement(tjc: int, sjc: int, has_small: bool, has_large: bool) -> int:
    """
    A. Joint involvement scoring:
      1 large joint                    -> 0
      2-10 large joints                -> 1
      1-3 small joints (± large)       -> 2
      4-10 small joints (± large)      -> 3
      >10 joints (at least 1 small)    -> 5
    """
    # Use the total number of affected joints (union of tender and swollen)
    total_joints = max(tjc, sjc)  # conservative: at least this many

    if has_small:
        if total_joints > 10:
            return 5
        elif total_joints >= 4:
            return 3
        elif total_joints >= 1:
            return 2
    elif has_large:
        if total_joints >= 2:
            return 1
        else:
            return 0
    else:
        # Default: if joint type unclear, treat as small joint involvement
        if total_joints > 10:
            return 5
        elif total_joints >= 4:
            return 3
        elif total_joints >= 1:
            return 2
        else:
            return 0


def score_serology(rf_result: str, rf_flag: str, rf_uln: float,
                    anti_ccp_result: str, anti_ccp_flag: str, anti_ccp_uln: float) -> int:
    """
    B. Serology scoring (score the HIGHEST):
      Negative RF AND negative anti-CCP   -> 0
      Low-positive RF OR low-positive CCP -> 2
      High-positive RF OR high-positive CCP -> 3
    Low-positive = ≤3× ULN; High-positive = >3× ULN
    """
    rf_score = _serology_item_score(rf_result, rf_flag, rf_uln)
    ccp_score = _serology_item_score(anti_ccp_result, anti_ccp_flag, anti_ccp_uln)
    return max(rf_score, ccp_score)


def _serology_item_score(result: str, flag: str, uln: float = None) -> int:
    """Score a single serology item (RF or anti-CCP)."""
    if not result:
        return 0
    r = result.lower().strip()
    f = (flag or "").upper().strip()

    # Try numeric interpretation first
    try:
        numeric_val = float(result)
        if uln is not None and uln > 0:
            ratio = numeric_val / uln
            if ratio > 3:
                return 3  # High-positive
            elif ratio > 1:
                return 2  # Low-positive
            else:
                return 0  # Normal/negative
        elif f == "H":
            # No ULN available but flagged high; assume at least low-positive
            return 2
        else:
            # Numeric value within normal range
            return 0
    except (ValueError, TypeError):
        pass

    # Text-based interpretation
    # Check for high-positive
    if "high" in r or "high-positive" in r or "high titer" in r or "strong positive" in r:
        return 3
    # Check for low-positive
    if "low" in r or "low-positive" in r or "weak positive" in r:
        return 2
    # Check flag
    if f == "H":
        # Could be high or just abnormal; check result text for quantification
        if "positive" in r and "high" not in r and "low" not in r:
            # Default high flag with positive result -> assume low-positive unless
            # text says "high"
            return 2
    # Positive without qualifier
    if r == "positive" or r.startswith("positive"):
        return 2  # default to low-positive
    # Negative
    if "negative" in r:
        return 0
    # Normal
    if "normal" in r or f == "N":
        return 0

    return 0


def score_acute_phase_reactants(esr_value: float, esr_normal_high: float,
                                 crp_value: float, crp_normal_high: float,
                                 esr_flag: str, crp_flag: str) -> int:
    """
    C. Acute-phase reactants:
      Normal CRP AND normal ESR -> 0
      Abnormal CRP OR abnormal ESR -> 1
    """
    esr_abnormal = False
    crp_abnormal = False

    if esr_value is not None and esr_normal_high is not None:
        esr_abnormal = esr_value > esr_normal_high
    elif esr_flag and esr_flag.upper() == "H":
        esr_abnormal = True

    if crp_value is not None and crp_normal_high is not None:
        crp_abnormal = crp_value > crp_normal_high
    elif crp_flag and crp_flag.upper() == "H":
        crp_abnormal = True

    return 1 if (esr_abnormal or crp_abnormal) else 0


def score_duration(duration_text: str) -> int:
    """
    D. Symptom duration:
      <6 weeks -> 0
      ≥6 weeks -> 1
    """
    t = (duration_text or "").lower()

    # Direct pattern matching
    if ">6 weeks" in t or ">=6 weeks" in t or "≥6 weeks" in t:
        return 1
    if "<6 weeks" in t:
        return 0

    # Try to extract duration in weeks/months
    # "X weeks", "X months"
    weeks_match = re.search(r'(\d+)\s*weeks?', t)
    months_match = re.search(r'(\d+)\s*months?', t)

    if months_match:
        months = int(months_match.group(1))
        return 1 if months >= 1.5 else 0  # ~6 weeks = 1.5 months
    if weeks_match:
        weeks = int(weeks_match.group(1))
        return 1 if weeks >= 6 else 0

    # If text mentions months or long duration keywords
    if any(kw in t for kw in ["months", "chronic", "long-standing", "years"]):
        return 1

    return 0


# ─── Database query helpers ────────────────────────────────────────────────────

async def query_lab_results(manager: MCPManager, patient_id: str) -> list:
    """Query laboratory results for RA-related markers."""
    sql = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = json.loads(result)
    return rows[0]["result"] if rows else []


async def query_admission_record(manager: MCPManager, patient_id: str) -> dict:
    """Query admission record for physical exam, history, symptoms."""
    sql = f"""
    SELECT chief_complaints, present_illness, physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = json.loads(result)
    return rows[0]["result"][0] if rows and rows[0]["result"] else {}


def find_lab_value(lab_results: list, keyword: str) -> dict:
    """Find a lab result by keyword in test_item_name."""
    for row in lab_results:
        name = (row.get("test_item_name") or "").lower()
        if keyword.lower() in name:
            return row
    return {}


def extract_tjc_sjc(text: str) -> tuple:
    """Extract TJC and SJC from physical examination text.
    Handles both structured format (e.g., 'TJC 2') and natural language
    (e.g., '1 tender and 1 swollen small hand joint').
    """
    tjc = None
    sjc = None
    t = text.lower()

    # Try structured format first
    tjc_match = re.search(r'TJC\s*(\d+)', text, re.IGNORECASE)
    sjc_match = re.search(r'SJC\s*(\d+)', text, re.IGNORECASE)
    if tjc_match:
        tjc = int(tjc_match.group(1))
    if sjc_match:
        sjc = int(sjc_match.group(1))

    # If not found, try natural language patterns
    if tjc is None:
        # Match patterns like '1 tender', '2 tender joints', 'X tender ... joint(s)'
        tender_match = re.search(r'(\d+)\s*tender', t)
        if tender_match:
            tjc = int(tender_match.group(1))

    if sjc is None:
        # Match patterns like '1 swollen', '2 swollen joints', 'X swollen ... joint(s)'
        swollen_match = re.search(r'(\d+)\s*swollen', t)
        if swollen_match:
            sjc = int(swollen_match.group(1))

    return tjc, sjc


# ─── Main calculation ────────────────────────────────────────────────────────

async def calculate(patient_id: str) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data
        lab_results = await query_lab_results(manager, patient_id)
        admission = await query_admission_record(manager, patient_id)

        # ─── Extract clinical data ────────────────────────────────────────
        physical_exam = admission.get("physical_examination", "")
        present_illness = admission.get("present_illness", "")
        chief_complaints = admission.get("chief_complaints", "")

        combined_clinical = f"{physical_exam} {present_illness} {chief_complaints}"

        # TJC / SJC
        tjc, sjc = extract_tjc_sjc(physical_exam)
        if tjc is None:
            tjc = 0
        if sjc is None:
            sjc = 0

        # Joint type
        has_small, has_large = classify_joints(combined_clinical)

        # ─── Lab values ──────────────────────────────────────────────────
        # RF
        rf = find_lab_value(lab_results, "rheumatoid factor")
        rf_result = rf.get("test_result", "")
        rf_flag = rf.get("abnormal_flag", "")
        try:
            rf_uln = float(rf.get("normal_high")) if rf.get("normal_high") else None
        except (ValueError, TypeError):
            rf_uln = None

        # Anti-CCP
        ccp = find_lab_value(lab_results, "anti-ccp")
        if not ccp:
            ccp = find_lab_value(lab_results, "cyclic citrullinated")
        if not ccp:
            ccp = find_lab_value(lab_results, "ccp")
        anti_ccp_result = ccp.get("test_result", "")
        anti_ccp_flag = ccp.get("abnormal_flag", "")
        try:
            anti_ccp_uln = float(ccp.get("normal_high")) if ccp.get("normal_high") else None
        except (ValueError, TypeError):
            anti_ccp_uln = None

        # ESR
        esr = find_lab_value(lab_results, "sedimentation rate")
        if not esr:
            esr = find_lab_value(lab_results, "esr")
        try:
            esr_value = float(esr.get("test_result", 0)) if esr.get("test_result") else None
        except (ValueError, TypeError):
            esr_value = None
        esr_normal_high = esr.get("normal_high")
        esr_flag = esr.get("abnormal_flag", "")

        # CRP
        crp = find_lab_value(lab_results, "c-reactive protein")
        if not crp:
            crp = find_lab_value(lab_results, "crp")
        try:
            crp_value = float(crp.get("test_result", 0)) if crp.get("test_result") else None
        except (ValueError, TypeError):
            crp_value = None
        crp_normal_high = crp.get("normal_high")
        crp_flag = crp.get("abnormal_flag", "")

        # ─── Calculate scores ─────────────────────────────────────────────
        joint_score = score_joint_involvement(tjc, sjc, has_small, has_large)
        serology_score = score_serology(rf_result, rf_flag, rf_uln, anti_ccp_result, anti_ccp_flag, anti_ccp_uln)
        acute_phase_score = score_acute_phase_reactants(
            esr_value, esr_normal_high, crp_value, crp_normal_high, esr_flag, crp_flag
        )
        duration_score = score_duration(chief_complaints + " " + present_illness)

        total_score = joint_score + serology_score + acute_phase_score + duration_score
        classification = "RA" if total_score >= 6 else "Not RA"

        # ─── Build output ─────────────────────────────────────────────────
        output = {
            "patient_id": patient_id,
            "criteria": "ACR/EULAR 2010 Rheumatoid Arthritis Classification",
            "domain_scores": {
                "A_joint_involvement": {
                    "score": joint_score,
                    "details": {
                        "tjc": tjc,
                        "sjc": sjc,
                        "has_small_joints": has_small,
                        "has_large_joints": has_large,
                    }
                },
                "B_serology": {
                    "score": serology_score,
                    "details": {
                        "rf_result": rf_result or "Not tested",
                        "anti_ccp_result": anti_ccp_result or "Not tested",
                    }
                },
                "C_acute_phase_reactants": {
                    "score": acute_phase_score,
                    "details": {
                        "esr_value": esr_value,
                        "esr_normal_high": esr_normal_high,
                        "esr_abnormal_flag": esr_flag or "N",
                        "crp_value": crp_value,
                        "crp_normal_high": crp_normal_high,
                        "crp_abnormal_flag": crp_flag or "N",
                    }
                },
                "D_symptom_duration": {
                    "score": duration_score,
                    "details": {
                        "chief_complaints": chief_complaints,
                    }
                },
            },
            "total_score": total_score,
            "classification": classification,
            "threshold": ">=6 classifies as RA",
        }

        return output

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="ACR/EULAR 2010 RA Classification Criteria Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
