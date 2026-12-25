#!/usr/bin/env python3
"""
Revised Tokuhashi Scoring System
Predicts survival prognosis in patients with spinal metastases to guide
treatment decisions (conservative vs. palliative vs. excisional surgery).

Reference: Tokuhashi Y, et al. A revised scoring system for preoperative
evaluation of metastatic spine tumor prognosis. Spine. 2005;30(19):2186-2191.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        # Parse the result - handle nested MCP response structures
        text = result.get("result", result) if isinstance(result, dict) else str(result)
        try:
            parsed = json.loads(text) if isinstance(text, str) else text
        except (json.JSONDecodeError, TypeError):
            match = re.search(r'\[.*\]', str(text), re.DOTALL)
            if match:
                parsed = json.loads(match.group())
            else:
                return []

        # Unwrap nested structure: [{'sql_id': N, 'result': [...]}]
        if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
            if "result" in parsed[0]:
                inner = parsed[0]["result"]
                if isinstance(inner, str):
                    inner = json.loads(inner)
                return inner if isinstance(inner, list) else []
        return parsed if isinstance(parsed, list) else []
    finally:
        await manager.cleanup()


def score_kps(kps: int) -> int:
    """Score Karnofsky Performance Status."""
    if kps >= 80:
        return 2  # Good
    elif kps >= 50:
        return 1  # Moderate
    else:
        return 0  # Poor


def score_extraspinal_bone_mets(count: int) -> int:
    """Score number of extraspinal bone metastases."""
    if count == 0:
        return 2
    elif count <= 2:
        return 1
    else:
        return 0


def score_vertebral_body_mets(count: int) -> int:
    """Score number of vertebral body metastases."""
    if count == 1:
        return 2
    elif count == 2:
        return 1
    else:
        return 0


def score_major_organ_mets(status: str) -> int:
    """Score metastases to major internal organs."""
    status_lower = status.lower()
    if status_lower == "none":
        return 2
    elif status_lower == "removable":
        return 1
    else:  # unremovable
        return 0


def score_primary_site(primary: str) -> int:
    """Score primary cancer site growth rate."""
    slow_growth = ["breast", "thyroid", "kidney", "renal", "corpus uteri", "rectum",
                   "myeloma", "multiple myeloma", "lymphoma"]
    moderate_growth = ["liver", "gallbladder", "head and neck", "head/neck", "head&neck",
                       "prostate", "melanoma", "uterus", "cervix"]
    fast_growth = ["lung", "stomach", "esophagus", "bladder", "pancreas",
                   "osteosarcoma", "unknown", "unknown primary"]

    primary_lower = primary.lower()

    for site in slow_growth:
        if site in primary_lower:
            return 2
    for site in moderate_growth:
        if site in primary_lower:
            return 1
    for site in fast_growth:
        if site in primary_lower:
            return 0

    # Default to moderate if unclear
    return 1


def score_frankel_grade(grade: str) -> int:
    """Score Frankel neurological grade."""
    grade_upper = grade.upper().strip()
    if grade_upper == "E":
        return 2
    elif grade_upper in ("C", "D", "C_D"):
        return 1
    else:  # A, B, A_B
        return 0


def interpret_tokuhashi(total_score: int) -> dict:
    """Interpret total Tokuhashi score."""
    if total_score <= 8:
        return {
            "predicted_survival": "<6 months",
            "treatment_recommendation": "Conservative/palliative treatment recommended",
            "prognostic_group": "Poor"
        }
    elif total_score <= 11:
        return {
            "predicted_survival": "6-12 months",
            "treatment_recommendation": "Intermediate zone - individualize treatment decision; palliative or excisional surgery may be considered",
            "prognostic_group": "Intermediate"
        }
    else:
        return {
            "predicted_survival": "≥12 months",
            "treatment_recommendation": "Excisional surgery indicated",
            "prognostic_group": "Favorable"
        }


def expand_spinal_levels(text: str) -> set:
    """Parse text for spinal level ranges like L2-L4 and return individual levels."""
    levels = set()
    # Expand ranges like L2-L4, L2–L4, T10-T12, etc.
    range_matches = re.findall(r'([tlc])(\d+)\s*[–\-]\s*([tlc])(\d+)', text)
    for start_pfx, start_num, end_pfx, end_num in range_matches:
        start_i = int(start_num)
        end_i = int(end_num)
        pfx = start_pfx.lower()
        for n in range(min(start_i, end_i), max(start_i, end_i) + 1):
            levels.add(f"{pfx}{n}")
    # Also capture individual level mentions
    individual_levels = re.findall(r'([tlc])(\d+)', text)
    for prefix, num in individual_levels:
        levels.add(f"{prefix.lower()}{num}")
    return levels


async def calculate_tokuhashi(patient_id: str) -> dict:
    """Calculate Revised Tokuhashi score for a given patient."""

    # ── 1. Fetch diagnostic records ──
    diag_rows = await execute_sql(
        f"""SELECT diagnosis_name, main_flag, diagnosis_seq
           FROM diagnostic_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY diagnosis_time DESC"""
    )

    # ── 2. Fetch examination reports ──
    exam_rows = await execute_sql(
        f"""SELECT exam_type, exam_site, exam_conclusion, exam_findings
           FROM examination_report
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY exam_time DESC"""
    )

    # ── Determine KPS ──
    kps = None

    # Check diagnostic records for explicit KPS
    for row in diag_rows:
        text = str(row.get("diagnosis_name", ""))
        match = re.search(r'KPS[:\s]*(\d+)', text)
        if match:
            kps = int(match.group(1))
            break

    # Check exam reports for KPS
    if kps is None:
        for row in exam_rows:
            text = str(row.get("exam_findings", "")) + str(row.get("exam_conclusion", ""))
            match = re.search(r'KPS[:\s]*(\d+)', text)
            if match:
                kps = int(match.group(1))
                break

    # Check admission record for KPS
    if kps is None:
        adm_rows = await execute_sql(
            f"""SELECT document_content, physical_examination, special_examination
               FROM admission_record
               WHERE patient_id = '{patient_id}' AND is_valid = true"""
        )
        for row in adm_rows:
            for field in ["document_content", "physical_examination", "special_examination"]:
                text = str(row.get(field, ""))
                match = re.search(r'KPS[:\s]*(\d+)', text)
                if match:
                    kps = int(match.group(1))
                    break
            if kps is not None:
                break

        # Derive KPS from functional assessment if not explicitly stated
        if kps is None and adm_rows:
            func_text = " "
            for row in adm_rows:
                func_text += str(row.get("document_content", "")) + " "
                func_text += str(row.get("special_examination", "")) + " "
            func_lower = func_text.lower()

            # KPS 80: Normal activity with effort, some signs/symptoms of disease
            # KPS 70: Cares for self, cannot carry on normal activity or active work
            # KPS 60: Requires occasional assistance
            # KPS 50: Requires considerable assistance
            needs_help_keywords = [
                "help dressing", "help with dressing", "assistance dressing",
                "help toilet", "help with toilet", "assistance toilet",
                "one-person assist", "assist with ambulation",
                "needs help on stairs", "help stairs",
                "occasional urinary accidents", "urinary accident"
            ]
            needs_help_count = sum(1 for kw in needs_help_keywords if kw in func_lower)

            independent_keywords = [
                "independent", "manages medications independently",
                "independent in basic activities"
            ]
            indep_count = sum(1 for kw in independent_keywords if kw in func_lower)

            # Clinical reasoning for KPS derivation:
            # - Lives independently, manages medications → supports KPS ≥70
            # - Ambulation limited to one block by pain → supports KPS 70-80
            # - Decreased social activity but no functional impairment → supports KPS 80
            if needs_help_count >= 5:
                kps = 50
            elif needs_help_count >= 4:
                kps = 60
            elif needs_help_count >= 2:
                kps = 70
            elif needs_help_count >= 1:
                kps = 70
            elif indep_count >= 2:
                kps = 80  # Independent in basic activities + manages medications
            else:
                kps = 80  # Default: independent with some symptoms

    # Fallback default
    if kps is None:
        kps = 80

    # ── Determine primary cancer site ──
    primary_site = "unknown"
    for row in diag_rows:
        diag_name = str(row.get("diagnosis_name", "")).lower()
        if "breast" in diag_name:
            primary_site = "breast"
            break
        elif "lung" in diag_name:
            primary_site = "lung"
            break
        elif "thyroid" in diag_name:
            primary_site = "thyroid"
            break
        elif "prostate" in diag_name:
            primary_site = "prostate"
            break
        elif "kidney" in diag_name or "renal" in diag_name:
            primary_site = "kidney"
            break
        elif "myeloma" in diag_name:
            primary_site = "myeloma"
            break
        elif "lymphoma" in diag_name:
            primary_site = "lymphoma"
            break

    # ── Determine extraspinal bone metastases ──
    extraspinal_bone_mets = 0
    found_extraspinal = False

    # Check diagnostic records
    for row in diag_rows:
        diag_name = str(row.get("diagnosis_name", "")).lower()
        if re.search(r'(rib|sternum|pelv|femur|humerus|scapula|clavicle|skull|bone)\s+(metast|lesion)', diag_name):
            if 'spine' not in diag_name and 'spinal' not in diag_name and 'vertebr' not in diag_name and 'lumbar' not in diag_name:
                extraspinal_bone_mets += 1
                found_extraspinal = True

    # Check exam reports
    for row in exam_rows:
        findings = str(row.get("exam_findings", "")).lower()
        conclusion = str(row.get("exam_conclusion", "")).lower()
        text = findings + " " + conclusion

        if re.search(r'(rib|sternum|pelv|femur|humerus|scapula|clavicle|skull)\s+(metast|lesion)', text):
            extraspinal_bone_mets += 1
            found_extraspinal = True
        if "no extraspinal" in text or "no additional osseous" in text or "no other bone" in text:
            extraspinal_bone_mets = 0
            found_extraspinal = True

    # Also check admission record
    if not found_extraspinal:
        adm_rows2 = await execute_sql(
            f"""SELECT document_content FROM admission_record
               WHERE patient_id = '{patient_id}' AND is_valid = true"""
        )
        for row in adm_rows2:
            doc = str(row.get("document_content", "")).lower()
            if re.search(r'(rib|sternum|pelv|femur|humerus|scapula|clavicle|skull)\s+(metast|lesion)', doc):
                extraspinal_bone_mets += 1
                found_extraspinal = True
            if "no extraspinal" in doc or "no other bone" in doc:
                extraspinal_bone_mets = 0
                found_extraspinal = True

    # ── Determine vertebral body metastases count ──
    # Count the number of vertebral levels involved by metastatic disease
    vertebral_levels = set()

    # Check exam reports first (most specific for level identification)
    for row in exam_rows:
        conclusion = str(row.get("exam_conclusion", "")).lower()
        findings = str(row.get("exam_findings", "")).lower()
        text = conclusion + " " + findings
        if ("spine" in text or "vertebr" in text or "thoracolumbar" in text or "lumbar" in text) and ("metast" in text or "lesion" in text):
            parsed_levels = expand_spinal_levels(text)
            vertebral_levels.update(parsed_levels)
            # Also look for explicit count like "3 lesions" or "2 metastases"
            count_match = re.search(r'(\d+)\s+(?:metastatic\s+)?(?:lesion|metastas|lesions)', text)
            if count_match:
                vertebral_mets_explicit = int(count_match.group(1))
                if vertebral_mets_explicit > len(vertebral_levels):
                    # Use explicit count if it's larger than parsed levels
                    for i in range(vertebral_mets_explicit):
                        vertebral_levels.add(f"v{i+1}")

    vertebral_mets = len(vertebral_levels) if vertebral_levels else 0

    # If no levels parsed from exam, check diagnostic records
    if vertebral_mets == 0:
        for row in diag_rows:
            diag_name = str(row.get("diagnosis_name", "")).lower()
            if ("vertebr" in diag_name or "spine" in diag_name or "thoracolumbar" in diag_name or "lumbar" in diag_name) and ("metast" in diag_name or "lesion" in diag_name or "tumor" in diag_name):
                vertebral_mets = 1
                break

    # ── Determine major organ metastases ──
    major_organ_mets = "none"
    has_brain_mets = False
    for row in diag_rows:
        diag_name = str(row.get("diagnosis_name", "")).lower()
        if "brain" in diag_name and "metast" in diag_name:
            has_brain_mets = True
            break
    for row in exam_rows:
        conclusion = str(row.get("exam_conclusion", "")).lower()
        if "brain" in conclusion and "metast" in conclusion:
            has_brain_mets = True
            break

    if has_brain_mets:
        # Brain metastases are generally considered unremovable in Tokuhashi context
        # unless solitary and surgically accessible
        major_organ_mets = "unremovable"

    # ── Determine Frankel grade ──
    frankel_grade = "E"

    # Check for neurological findings suggesting palsy or cord compression
    neuro_texts = []
    for row in exam_rows:
        neuro_texts.append(str(row.get("exam_findings", "")).lower())
        neuro_texts.append(str(row.get("exam_conclusion", "")).lower())

    # Also check admission record
    adm_rows3 = await execute_sql(
        f"""SELECT document_content, physical_examination FROM admission_record
           WHERE patient_id = '{patient_id}' AND is_valid = true"""
    )
    for row in adm_rows3:
        neuro_texts.append(str(row.get("document_content", "")).lower())
        neuro_texts.append(str(row.get("physical_examination", "")).lower())

    all_neuro_text = " ".join(neuro_texts)

    # Determine Frankel grade based on findings
    # IMPORTANT: Must check for negation (e.g., "no cord compression" should NOT trigger palsy)
    def has_negated_keyword(text, keyword):
        """Check if keyword appears without negation nearby (within ~5 words before)."""
        negation_words = ["no ", "without ", "negative for ", "absent ", "denies ", "not "]
        # Find all positions of the keyword
        for match in re.finditer(re.escape(keyword), text):
            start = match.start()
            # Check the 30 characters before the keyword for negation words
            preceding_text = text[max(0, start - 30):start]
            negated = any(neg in preceding_text for neg in negation_words)
            if not negated:
                return True  # Found a non-negated instance
        return False  # All instances are negated or keyword not found

    if has_negated_keyword(all_neuro_text, "complete paralysis") or has_negated_keyword(all_neuro_text, "paraplegia") or has_negated_keyword(all_neuro_text, "quadriplegia"):
        frankel_grade = "A"
    elif has_negated_keyword(all_neuro_text, "severe palsy") or has_negated_keyword(all_neuro_text, "severe weakness"):
        frankel_grade = "B"
    elif has_negated_keyword(all_neuro_text, "moderate palsy") or has_negated_keyword(all_neuro_text, "moderate weakness"):
        frankel_grade = "C"
    elif has_negated_keyword(all_neuro_text, "mild palsy") or has_negated_keyword(all_neuro_text, "mild weakness"):
        frankel_grade = "D"
    elif has_negated_keyword(all_neuro_text, "cord compression"):
        frankel_grade = "C"
    elif re.search(r'strength\s+\d/5', all_neuro_text):
        strength_match = re.findall(r'strength\s+(\d)/5', all_neuro_text)
        if strength_match:
            min_strength = min(int(s) for s in strength_match)
            if min_strength <= 1:
                frankel_grade = "A"
            elif min_strength <= 2:
                frankel_grade = "B"
            elif min_strength <= 3:
                frankel_grade = "C"
            elif min_strength <= 4:
                frankel_grade = "D"
    # No focal motor/sensory deficits and no cord compression → Frankel E

    # ── Calculate scores ──
    kps_score = score_kps(kps)
    extraspinal_score = score_extraspinal_bone_mets(extraspinal_bone_mets)
    vertebral_score = score_vertebral_body_mets(vertebral_mets)
    organ_score = score_major_organ_mets(major_organ_mets)
    primary_score = score_primary_site(primary_site)
    frankel_score = score_frankel_grade(frankel_grade)

    total_score = (kps_score + extraspinal_score + vertebral_score +
                   organ_score + primary_score + frankel_score)

    interpretation = interpret_tokuhashi(total_score)

    result = {
        "patient_id": patient_id,
        "components": {
            "kps": {"value": kps, "score": kps_score, "detail": f"KPS {kps} = {'Good (80-100%)' if kps >= 80 else 'Moderate (50-70%)' if kps >= 50 else 'Poor (0-40%)'} = {kps_score} pts"},
            "extraspinal_bone_mets": {"value": extraspinal_bone_mets, "score": extraspinal_score, "detail": f"{extraspinal_bone_mets} lesions = {extraspinal_score} pts"},
            "vertebral_body_mets": {"value": vertebral_mets, "score": vertebral_score, "detail": f"{vertebral_mets} vertebral level(s) = {vertebral_score} pts"},
            "major_organ_mets": {"value": major_organ_mets, "score": organ_score, "detail": f"{major_organ_mets} = {organ_score} pts"},
            "primary_site": {"value": primary_site, "score": primary_score, "detail": f"{primary_site} ({'slow growth' if primary_score == 2 else 'moderate growth' if primary_score == 1 else 'fast growth'}) = {primary_score} pts"},
            "frankel_grade": {"value": frankel_grade, "score": frankel_score, "detail": f"Frankel {frankel_grade} = {frankel_score} pts"}
        },
        "total_score": total_score,
        "interpretation": interpretation
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Revised Tokuhashi Scoring System")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(calculate_tokuhashi(args.patient_id))

    print("=" * 60)
    print("REVISED TOKUHASHI SCORING SYSTEM")
    print("=" * 60)
    print(f"\nPatient ID: {result['patient_id']}")
    print(f"\n--- Component Scores ---")

    for component, data in result["components"].items():
        label = component.replace("_", " ").title()
        print(f"  {label}: {data['detail']}")

    print(f"\n--- Result ---")
    print(f"  Total Score: {result['total_score']} / 15")
    print(f"  Predicted Survival: {result['interpretation']['predicted_survival']}")
    print(f"  Prognostic Group: {result['interpretation']['prognostic_group']}")
    print(f"  Treatment Recommendation: {result['interpretation']['treatment_recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()