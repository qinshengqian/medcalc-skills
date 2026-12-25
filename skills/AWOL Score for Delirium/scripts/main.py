import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for AWOL Score components."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and clinical data
    query = f"""
    SELECT
      p.patient_id,
      p.birth_date,
      e.patient_age AS exam_age,
      e.patient_age_unit AS exam_age_unit,
      e.medical_history,
      e.exam_findings,
      e.intact_exam_report,
      e.clinic_diag_name,
      a.document_content,
      a.physical_examination,
      a.admission_diagnosis,
      a.present_illness,
      a.chief_complaints,
      v.patient_age AS visit_age,
      v.patient_age_unit AS visit_age_unit
    FROM patient_information p
    LEFT JOIN examination_report e ON e.patient_id = p.patient_id
    LEFT JOIN admission_record a ON a.patient_id = p.patient_id
    LEFT JOIN visit_inpatient v ON v.patient_id = p.patient_id
    WHERE p.patient_id = '{patient_id}'
    ORDER BY e.report_time DESC NULLS LAST, a.record_time DESC NULLS LAST
    LIMIT 5;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_rows(result):
    """Parse the SQL result from MCPManager into a list of row dicts.
    
    MCPManager returns format like:
    [{'sql_id': 0, 'result': [{actual_row_data}, ...]}]
    """
    rows = []
    try:
        # Handle the nested sql_id/result format
        if isinstance(result, list):
            for item in result:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, dict):
                        rows.append(inner)
                elif isinstance(item, dict):
                    rows.append(item)
                else:
                    rows.append(item)
        elif isinstance(result, dict):
            if "result" in result:
                inner = result["result"]
                if isinstance(inner, str):
                    parsed_inner = json.loads(inner)
                    if isinstance(parsed_inner, list):
                        for item in parsed_inner:
                            if isinstance(item, dict) and "result" in item:
                                rows.extend(item["result"] if isinstance(item["result"], list) else [item["result"]])
                            else:
                                rows.append(item)
                    else:
                        rows.append(parsed_inner)
                elif isinstance(inner, list):
                    for item in inner:
                        if isinstance(item, dict) and "result" in item:
                            rows.extend(item["result"] if isinstance(item["result"], list) else [item["result"]])
                        else:
                            rows.append(item)
                else:
                    rows = [inner] if inner else []
            else:
                rows = [result]
        elif isinstance(result, str):
            parsed = json.loads(result)
            return parse_rows(parsed)  # Recurse with parsed data
    except (json.JSONDecodeError, TypeError):
        pass
    return rows


def parse_age(rows: list) -> int:
    """Extract patient age from EHR data."""
    for row in rows:
        if not isinstance(row, dict):
            continue
        # Check visit_inpatient age first (most reliable)
        if row.get("visit_age") is not None:
            age = int(row["visit_age"])
            age_unit = row.get("visit_age_unit", "years")
            if age_unit and "year" in age_unit.lower():
                return age
        # Check examination_report age
        if row.get("exam_age") is not None:
            age = int(row["exam_age"])
            age_unit = row.get("exam_age_unit", "years")
            if age_unit and "year" in age_unit.lower():
                return age
        # Check legacy column name
        if row.get("patient_age") is not None:
            return int(row["patient_age"])
    return None


def parse_illness_severity(rows: list) -> str:
    """Extract nursing illness severity from clinical text.

    The AWOL 'L' component refers to the overall nursing assessment of
    illness severity (not ill / mildly ill / moderately ill / severely ill /
    moribund).  We first look for explicit severity phrases; if none are
    found we infer severity from acute clinical indicators (acute diagnoses,
    vital-sign abnormalities, delirium, etc.).
    """
    import re

    text_fields = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for field in ["medical_history", "exam_findings", "intact_exam_report",
                      "document_content", "physical_examination",
                      "admission_diagnosis", "present_illness",
                      "chief_complaints"]:
            if row.get(field):
                text_fields.append(row[field].lower())

    combined_text = " ".join(text_fields)

    # ---- Tier 1: explicit severity phrases (highest priority) ----
    # Note: we must exclude constructs like "mildly ill-appearing" which describe
    # physical appearance, not the formal nursing illness severity assessment.
    if "moribund" in combined_text:
        return "moribund"
    # Use word-boundary-aware checks to avoid matching "ill-appearing"
    if re.search(r"\bseverely ill\b(?!-appearing)", combined_text):
        return "severely ill"
    if re.search(r"\bmoderately ill\b(?!-appearing)", combined_text):
        return "moderately ill"
    if re.search(r"\bmildly ill\b(?!-appearing)", combined_text):
        return "mildly ill"
    if re.search(r"\bnot ill\b(?!-appearing)", combined_text):
        return "not ill"

    # ---- Tier 2: infer from acute clinical indicators ----
    # Acute infection / sepsis indicators
    acute_infection_kw = ["acute urinary tract infection", "acute uti",
                          "sepsis", "septic", "pneumonia",
                          "bacteremia", "cellulitis", "acute infection"]
    # Acute systemic illness indicators
    acute_systemic_kw = ["acute delirium", "delirium", "acute kidney injury",
                         "acute respiratory failure", "acute heart failure",
                         "dehydration", "emergent admission",
                         "acute change", "acute fracture", "fracture requiring",
                         "urgent operat", "urgent surg", "emergent surg",
                         "emergent operat", "urgent repair", "orif",
                         "open reduction", "hip fracture"]
    # High-acuity vital-sign cues (these are common in moderately+ ill patients)
    vital_acuity_kw = ["tachycardic", "tachypneic", "hypotensive",
                       "hypoxic", "febrile"]

    acute_count = 0
    for kw in acute_infection_kw + acute_systemic_kw + vital_acuity_kw:
        if kw in combined_text:
            acute_count += 1

    # Multiple acute indicators → at least moderately ill
    if acute_count >= 2:
        return "moderately ill"
    if acute_count == 1:
        return "mildly ill"

    # ---- Tier 3: cautious fallback on single-word severity adjectives ----
    # Only use these when NOT in a narrow medical phrase that would
    # mis-classify (e.g. "mild pain" should not make the patient "mildly ill")
    # We check that the word is not preceded by a noun like "pain" or "distress"
    for level, pattern in [("severely ill", r"\bsevere\b(?!\s+(pain|distress))"),
                           ("moderately ill", r"\bmoderate\b(?!\s+(frailty|pain|distress))"),
                           ("mildly ill", r"\bmild\b(?!\s+(pain|distress|displacement|weakness|tenderness|swelling|redness|tenderness))")]:
        if re.search(pattern, combined_text):
            return level

    return "unknown"


def parse_orientation(rows: list) -> bool:
    """Determine if patient is oriented based on clinical text.
    Returns True if oriented, False if disoriented."""
    text_fields = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for field in ["exam_findings", "intact_exam_report", "document_content",
                      "physical_examination", "present_illness",
                      "admission_diagnosis", "chief_complaints"]:
            if row.get(field):
                text_fields.append(row[field].lower())

    combined_text = " ".join(text_fields)

    # Check for disorientation indicators
    disorientation_keywords = ["disoriented", "disorientation",
                               "impaired orientation", "orientation impaired",
                               "disorganized thought", "altered alertness",
                               "fluctuating alertness", "confused", "delirium"]
    for keyword in disorientation_keywords:
        if keyword in combined_text:
            return False  # Disoriented

    return True  # Oriented (default assumption)


def parse_spells_world(rows: list) -> bool:
    """Determine if patient can spell 'world' backward based on clinical text.
    Returns True if able, False if unable."""
    text_fields = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for field in ["exam_findings", "intact_exam_report", "document_content",
                      "physical_examination", "present_illness",
                      "admission_diagnosis", "chief_complaints"]:
            if row.get(field):
                text_fields.append(row[field].lower())

    combined_text = " ".join(text_fields)

    # If patient is intubated, has delirium, or cognitive impairment,
    # they cannot perform cognitive testing
    inability_keywords = ["intubated", "delirium", "inattentive", "inattention",
                          "reduced attention", "attention reduced",
                          "impaired attention", "attention impaired",
                          "disorganized", "unable to", "cognitive impairment",
                          "fluctuating alertness", "altered alertness",
                          "mechanically ventilated"]
    for keyword in inability_keywords:
        if keyword in combined_text:
            return False  # Unable to spell world backward

    return True  # Able (default assumption)


def calculate_awol_score(age: int, spells_world_backward: bool,
                         oriented: bool, illness_severity: str) -> dict:
    """Calculate the AWOL Score for Delirium."""
    score = 0
    details = {}

    # Age component
    age_point = 1 if age is not None and age >= 80 else 0
    score += age_point
    details["age"] = {"value": age, "point": age_point,
                     "criterion": ">=80 years = +1"}

    # Spells "World" backward component
    world_point = 0 if spells_world_backward else 1
    score += world_point
    details["spells_world_backward"] = {"value": spells_world_backward,
                                        "point": world_point,
                                        "criterion": "Unable = +1"}

    # Orientation component
    orientation_point = 0 if oriented else 1
    score += orientation_point
    details["oriented"] = {"value": oriented, "point": orientation_point,
                          "criterion": "Disoriented = +1"}

    # Illness severity component
    severity_point = 1 if illness_severity in ["moderately ill",
                                                "severely ill",
                                                "moribund"] else 0
    score += severity_point
    details["illness_severity"] = {"value": illness_severity,
                                  "point": severity_point,
                                  "criterion": "Moderate/Severe/Moribund = +1"}

    # Risk stratification
    if score == 0:
        risk_level = "Low"
    elif score == 1:
        risk_level = "Moderate"
    else:
        risk_level = "High"

    return {
        "awol_score": score,
        "risk_level": risk_level,
        "details": details,
        "interpretation": (
            f"AWOL Score = {score}/4 ({risk_level} risk). "
            f"Consider delirium prevention measures in patients with higher AWOL scores. "
            f"Score >=2 indicates high risk for developing delirium during hospitalization."
        )
    }


async def main():
    parser = argparse.ArgumentParser(description="AWOL Score for Delirium Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                       help="Patient ID for calculation")
    args = parser.parse_args()

    # Get patient data from EHR
    result = await get_patient_data(args.patient_id)

    # Parse the SQL result
    rows = parse_rows(result)

    if not rows:
        print(f"No data found for patient {args.patient_id}")
        return

    # Extract AWOL components
    age = parse_age(rows)
    if age is None:
        print("Warning: Could not determine age from EHR data, using 0 as default")
        age = 0
    illness_severity = parse_illness_severity(rows)
    oriented = parse_orientation(rows)
    spells_world = parse_spells_world(rows)

    # Calculate score
    awol_result = calculate_awol_score(age, spells_world, oriented, illness_severity)

    # Output results
    print(json.dumps(awol_result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
