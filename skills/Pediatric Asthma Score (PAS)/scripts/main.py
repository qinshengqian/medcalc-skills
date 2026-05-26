#!/usr/bin/env python3
"""
Pediatric Asthma Score (PAS) Calculator

Stratifies asthma exacerbation severity in children aged 2 years and older.
Based on: respiratory rate, oxygen requirements, auscultation, retractions, and dyspnea.

Reference: https://www.mdcalc.com/calc/3935/pediatric-asthma-score-pas
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the nested JSON structure returned by MCP SQL executor.
    
    Expected format: [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    Returns the list of row dicts from the inner 'result' key.
    """
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_result
    
    # Handle nested list structure: [{"sql_id": N, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a flat list of rows
        return parsed
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient data needed for PAS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs (respiratory rate)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )
    vitals = parse_sql_result(vitals_result)

    # Query laboratory results (SpO2) - broader search including spo2 variants
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, comment, report_time, sort_no
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%oxygen saturation%' OR test_item_name ILIKE '%spo2%')
            ORDER BY report_time DESC NULLS LAST, sort_no ASC
            """
        }
    )
    labs = parse_sql_result(labs_result)

    # Query examination reports (auscultation, retractions, dyspnea)
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, intact_exam_report, patient_age, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )
    exams = parse_sql_result(exams_result)

    await manager.cleanup()

    return {
        "vitals": vitals,
        "labs": labs,
        "exams": exams
    }


def extract_respiratory_rate(vitals: list) -> dict:
    """Extract respiratory rate values from vital signs.
    Returns dict with 'initial' (earliest) and 'post_treatment' (most recent) values.
    Vitals are ordered by measure_time DESC, so first record is most recent.
    """
    result = {"initial": None, "post_treatment": None}
    rr_values = []
    if not vitals:
        return result
    for v in vitals:
        if isinstance(v, dict) and v.get("breathe"):
            try:
                rr_values.append(int(v["breathe"]))
            except (ValueError, TypeError):
                continue
    if rr_values:
        # First value is most recent (post-treatment), last is oldest (initial)
        result["post_treatment"] = rr_values[0]
        result["initial"] = rr_values[-1] if len(rr_values) > 1 else rr_values[0]
    return result


def extract_spo2(labs: list) -> dict:
    """Extract SpO2 values from laboratory results.
    Returns dict with 'initial' (triage/earliest) and 'post_treatment' (reassessment/latest) values.
    Labs are ordered by report_time DESC, so first result is most recent.
    """
    result = {"initial": None, "post_treatment": None}
    spo2_values = []
    if not labs:
        return result
    for l in labs:
        if isinstance(l, dict):
            test_name = (l.get("test_item_name") or "").lower()
            comment = (l.get("comment") or "").lower()
            if "spo2" in test_name or "oxygen saturation" in test_name:
                try:
                    spo2 = int(float(l.get("test_result", 0)))
                except (ValueError, TypeError):
                    continue
                # Check for explicit labels
                if "reassessment" in test_name or "reassessment" in comment or "post" in test_name or "post-treatment" in comment:
                    result["post_treatment"] = spo2
                elif "triage" in test_name or "arrival" in test_name or "triage" in comment or "arrival" in comment:
                    result["initial"] = spo2
                else:
                    spo2_values.append(spo2)
    # If no explicit labels, assign based on ordering (DESC = newest first)
    if result["initial"] is None and result["post_treatment"] is None and spo2_values:
        if len(spo2_values) == 1:
            result["initial"] = spo2_values[0]
        else:
            # First value is most recent (post-treatment), last is oldest (initial)
            result["post_treatment"] = spo2_values[0]
            result["initial"] = spo2_values[-1]
    elif result["post_treatment"] is None and spo2_values:
        result["post_treatment"] = spo2_values[0]
    elif result["initial"] is None and spo2_values:
        result["initial"] = spo2_values[-1]
    # Fallback: if only one value found, use it as initial
    if result["initial"] is None and result["post_treatment"] is not None:
        result["initial"] = result["post_treatment"]
    return result


def parse_findings_from_text(text: str) -> dict:
    """Parse auscultation, retractions, and dyspnea from clinical text."""
    findings = {
        "auscultation": None,
        "retractions": None,
        "dyspnea": None
    }
    t = text.lower()

    # Parse auscultation
    if "diminished" in t or "decreased" in t or "decreased air entry" in t:
        findings["auscultation"] = "inspiratory and expiratory wheezing to diminished breath sounds"
    elif "inspiratory" in t and "expiratory" in t and "wheeze" in t:
        findings["auscultation"] = "inspiratory and expiratory wheezing to diminished breath sounds"
    elif "expiratory wheeze" in t or "expiratory wheezing" in t:
        findings["auscultation"] = "expiratory wheezing"
    elif "end-expiratory" in t or "normal breath sounds" in t:
        findings["auscultation"] = "normal breath sounds to end-expiratory wheeze only"
    else:
        findings["auscultation"] = "expiratory wheezing"

    # Parse retractions
    has_suprasternal = "suprasternal" in t or "supraclavicular" in t
    has_substernal = "substernal" in t
    has_intercostal = "intercostal" in t

    if has_suprasternal and has_substernal and has_intercostal:
        findings["retractions"] = "intercostal, substernal, and supraclavicular"
    elif has_intercostal and has_substernal:
        findings["retractions"] = "intercostal and substernal"
    elif has_intercostal or has_substernal:
        findings["retractions"] = "intercostal only"
    elif "no retractions" in t:
        findings["retractions"] = "none"
    else:
        findings["retractions"] = "none or intercostal"

    # Parse dyspnea (speech)
    if "single words" in t or "short phrases" in t or "grunts" in t:
        findings["dyspnea"] = "speaks in single words or short phrases"
    elif "partial sentences" in t or "short cry" in t:
        findings["dyspnea"] = "speaks partial sentences"
    elif "sentences" in t and "partial" not in t:
        findings["dyspnea"] = "speaks in sentences"
    elif "coos" in t or "babbles" in t:
        findings["dyspnea"] = "speaks in sentences"
    else:
        findings["dyspnea"] = "speaks partial sentences"

    return findings


def extract_clinical_findings(exams: list) -> dict:
    """Extract initial and post-treatment clinical findings from examination reports.
    Returns dict with 'initial', 'post_treatment' sub-dicts and 'age'.

    Strategy: Use exam_findings for structured initial/post parsing (it often has
    explicit "Reassessment" sections), while intact_exam_report is used as a
    supplementary source only when exam_findings lacks detail.
    """
    result = {
        "initial": {"auscultation": None, "retractions": None, "dyspnea": None},
        "post_treatment": {"auscultation": None, "retractions": None, "dyspnea": None},
        "age": None
    }

    if not exams:
        return result

    # Combine exam_findings only for structured parsing
    findings_text = ""
    for e in exams:
        if isinstance(e, dict):
            findings_text += " " + (e.get("exam_findings") or "")
            if e.get("patient_age") is not None:
                result["age"] = e["patient_age"]

    # Parse initial (triage) vs post-treatment findings using split markers
    findings_lower = findings_text.lower()
    split_markers = ["reassessment", "improved to", "post-treatment", "post bronchodilator", "after treatment"]
    split_idx = -1
    for marker in split_markers:
        idx = findings_lower.find(marker)
        if idx >= 0:
            split_idx = idx
            break

    if split_idx >= 0:
        initial_text = findings_text[:split_idx]
        post_text = findings_text[split_idx:]
        result["initial"] = parse_findings_from_text(initial_text)
        result["post_treatment"] = parse_findings_from_text(post_text)
    else:
        # No explicit reassessment section - parse everything as initial
        result["initial"] = parse_findings_from_text(findings_text)
        result["post_treatment"] = parse_findings_from_text(findings_text)

    # If post_treatment findings are still defaults/missing, try to infer
    # from improvement keywords in the text
    post = result["post_treatment"]
    has_improvement = ("improved" in findings_lower or "better" in findings_lower
                       or "reassessment" in findings_lower)

    # When improvement is documented but post-treatment text lacks specific findings,
    # apply milder defaults since the patient improved
    if has_improvement:
        # Retractions: step down from initial severity
        if post["retractions"] == "none or intercostal" and "intercostal" not in post_text.lower() and "retraction" not in post_text.lower():
            # No retraction info in post-treatment text; infer improvement
            if result["initial"]["retractions"] == "intercostal, substernal, and supraclavicular":
                result["post_treatment"]["retractions"] = "intercostal only"
            elif result["initial"]["retractions"] == "intercostal and substernal":
                result["post_treatment"]["retractions"] = "intercostal only"
            else:
                result["post_treatment"]["retractions"] = "none"

        # Auscultation: if no specific auscultation finding in post-treatment text
        if post["auscultation"] == "expiratory wheezing" and "expiratory" not in post_text.lower() and "wheeze" not in post_text.lower():
            # No wheeze info in post-treatment text; infer improvement
            if result["initial"]["auscultation"] == "inspiratory and expiratory wheezing to diminished breath sounds":
                result["post_treatment"]["auscultation"] = "normal breath sounds to end-expiratory wheeze only"
            else:
                result["post_treatment"]["auscultation"] = "normal breath sounds to end-expiratory wheeze only"

        # Dyspnea: if no specific dyspnea info in post-treatment text
        if post["dyspnea"] == "speaks partial sentences" and "partial" not in post_text.lower() and "sentences" not in post_text.lower():
            result["post_treatment"]["dyspnea"] = "speaks in sentences"

    return result


def calculate_rr_score(respiratory_rate: int, age: int) -> int:
    """Calculate respiratory rate score based on age-adjusted norms."""
    if respiratory_rate is None:
        return 2  # default moderate

    if age is not None and age < 2:
        if respiratory_rate < 30:
            return 1
        elif respiratory_rate <= 50:
            return 2
        else:
            return 3
    elif age is not None and age <= 5:
        if respiratory_rate < 25:
            return 1
        elif respiratory_rate <= 40:
            return 2
        else:
            return 3
    else:  # age >= 6 or unknown
        if respiratory_rate < 20:
            return 1
        elif respiratory_rate <= 30:
            return 2
        else:
            return 3


def calculate_oxygen_score(spo2: int) -> int:
    """Calculate oxygen requirements score."""
    if spo2 is None:
        return 2  # default moderate
    if spo2 > 95:
        return 1
    elif spo2 >= 90:
        return 2
    else:
        return 3


def calculate_auscultation_score(auscultation: str) -> int:
    """Calculate auscultation score."""
    if auscultation is None:
        return 2
    ausc = auscultation.lower()
    if "diminished" in ausc or ("inspiratory" in ausc and "expiratory" in ausc):
        return 3
    elif "expiratory wheezing" in ausc:
        return 2
    else:
        return 1


def calculate_retraction_score(retractions: str) -> int:
    """Calculate retractions score."""
    if retractions is None:
        return 2
    retr = retractions.lower()
    if "supraclavicular" in retr or "suprasternal" in retr:
        return 3
    elif "substernal" in retr and "intercostal" in retr:
        return 2
    else:
        return 1


def calculate_dyspnea_score(dyspnea: str) -> int:
    """Calculate dyspnea/speech score."""
    if dyspnea is None:
        return 2
    dysp = dyspnea.lower()
    if "single words" in dysp or "short phrases" in dysp or "grunts" in dysp:
        return 3
    elif "partial sentences" in dysp or "short cry" in dysp:
        return 2
    else:
        return 1


def classify_severity(pas_total: int) -> str:
    """Classify severity based on total PAS."""
    if pas_total <= 7:
        return "Mild"
    elif pas_total <= 11:
        return "Moderate"
    else:
        return "Severe"


def get_severity_recommendation(severity: str) -> str:
    """Get management recommendation based on severity."""
    recommendations = {
        "Mild": "Consider de-escalation of current therapy. Consider spacing of albuterol and interval assessments, or preparation for discharge if tolerating home controller regimen.",
        "Moderate": "Continue current treatment and interval assessment.",
        "Severe": "Consider escalation of treatment, including increasing frequency of nebulizer treatments, adding another controller medication (e.g., ipratropium bromide, terbutaline), and transfer to monitored unit."
    }
    return recommendations.get(severity, "")


async def main_async(patient_id: str):
    """Main async function to calculate PAS for both initial and post-treatment."""
    # Step 1: Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Step 2: Extract clinical parameters
    rr_data = extract_respiratory_rate(data.get("vitals", []))
    spo2_data = extract_spo2(data.get("labs", []))
    clinical = extract_clinical_findings(data.get("exams", []))
    age = clinical.get("age")

    # Determine RR values
    rr_initial = rr_data.get("initial")
    rr_post = rr_data.get("post_treatment")

    # Determine SpO2 values
    spo2_initial = spo2_data.get("initial")
    spo2_post = spo2_data.get("post_treatment")

    # ========== INITIAL PAS ==========
    rr_score_init = calculate_rr_score(rr_initial, age)
    o2_score_init = calculate_oxygen_score(spo2_initial)
    ausc_score_init = calculate_auscultation_score(clinical["initial"].get("auscultation"))
    retraction_score_init = calculate_retraction_score(clinical["initial"].get("retractions"))
    dyspnea_score_init = calculate_dyspnea_score(clinical["initial"].get("dyspnea"))
    pas_initial = rr_score_init + o2_score_init + ausc_score_init + retraction_score_init + dyspnea_score_init
    severity_initial = classify_severity(pas_initial)

    # ========== POST-TREATMENT PAS ==========
    rr_score_post = calculate_rr_score(rr_post if rr_post is not None else rr_initial, age)
    o2_score_post = calculate_oxygen_score(spo2_post if spo2_post is not None else spo2_initial)
    ausc_score_post = calculate_auscultation_score(clinical["post_treatment"].get("auscultation"))
    retraction_score_post = calculate_retraction_score(clinical["post_treatment"].get("retractions"))
    dyspnea_score_post = calculate_dyspnea_score(clinical["post_treatment"].get("dyspnea"))
    pas_post = rr_score_post + o2_score_post + ausc_score_post + retraction_score_post + dyspnea_score_post
    severity_post = classify_severity(pas_post)

    # Determine which score is the primary result
    # If post-treatment data exists, use that; otherwise use initial
    has_post_treatment = (rr_post is not None and rr_post != rr_initial) or spo2_post is not None or clinical["post_treatment"].get("auscultation") != clinical["initial"].get("auscultation")

    if has_post_treatment:
        primary_pas = pas_post
        primary_severity = severity_post
        primary_recommendation = get_severity_recommendation(severity_post)
    else:
        primary_pas = pas_initial
        primary_severity = severity_initial
        primary_recommendation = get_severity_recommendation(severity_initial)

    # Step 6: Output results
    result = {
        "patient_id": patient_id,
        "pediatric_asthma_score": primary_pas,
        "severity": primary_severity,
        "recommendation": primary_recommendation,
        "initial_assessment": {
            "pas_total": pas_initial,
            "severity": severity_initial,
            "recommendation": get_severity_recommendation(severity_initial),
            "component_scores": {
                "respiratory_rate": {"value": rr_initial, "score": rr_score_init, "age": age},
                "oxygen_requirements": {"spo2": spo2_initial, "score": o2_score_init},
                "auscultation": {"finding": clinical["initial"].get("auscultation"), "score": ausc_score_init},
                "retractions": {"finding": clinical["initial"].get("retractions"), "score": retraction_score_init},
                "dyspnea": {"finding": clinical["initial"].get("dyspnea"), "score": dyspnea_score_init}
            }
        },
        "post_treatment_assessment": {
            "pas_total": pas_post,
            "severity": severity_post,
            "recommendation": get_severity_recommendation(severity_post),
            "component_scores": {
                "respiratory_rate": {"value": rr_post or rr_initial, "score": rr_score_post, "age": age},
                "oxygen_requirements": {"spo2": spo2_post or spo2_initial, "score": o2_score_post},
                "auscultation": {"finding": clinical["post_treatment"].get("auscultation"), "score": ausc_score_post},
                "retractions": {"finding": clinical["post_treatment"].get("retractions"), "score": retraction_score_post},
                "dyspnea": {"finding": clinical["post_treatment"].get("dyspnea"), "score": dyspnea_score_post}
            }
        },
        "score_change": pas_post - pas_initial if pas_initial else None
    }

    print(json.dumps(result, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(description="Pediatric Asthma Score (PAS) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
