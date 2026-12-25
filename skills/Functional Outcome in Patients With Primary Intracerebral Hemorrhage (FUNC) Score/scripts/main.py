#!/usr/bin/env python3
"""
FUNC Score Calculator
Predicts the probability of functional independence at 90 days
in patients with primary intracerebral hemorrhage.

Reference: Rost NS et al. Neurology. 2008;71(19):1534-1538.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the raw result string from MCP SQL execution into a list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, list):
        # Already parsed
        if len(raw_result) > 0 and isinstance(raw_result[0], dict):
            rows = raw_result[0].get("result", [])
            return rows if isinstance(rows, list) else []
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict):
                rows = first.get("result", [])
                if isinstance(rows, list):
                    return rows
                return []
        return []
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all required FUNC score components from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "age": None,
        "ich_volume_ml": None,
        "ich_volume_method": None,
        "gcs": None,
        "gcs_inferred": None,
        "ich_location": None,
        "pre_ich_cognitive_impairment": False,
    }

    # ── 1. Patient Age ──
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_age, patient_age_unit "
                "FROM examination_report "
                f"WHERE patient_id = '{patient_id}' "
                "AND patient_age IS NOT NULL "
                "LIMIT 1"
            )
        },
    )
    age_rows = parse_sql_result(age_result)
    if age_rows:
        age_val = age_rows[0].get("patient_age")
        age_unit = age_rows[0].get("patient_age_unit", "")
        if age_val is not None and str(age_unit).lower()[:3] in ("yea", "yr", "y"):
            data["age"] = int(age_val)

    # ── 2. ICH Volume & Location (from CT examination reports) ──
    ich_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_findings, exam_conclusion "
                "FROM examination_report "
                f"WHERE patient_id = '{patient_id}' "
                "AND (exam_findings ILIKE '%hemorrhage%' "
                "OR exam_conclusion ILIKE '%hemorrhage%') "
                "ORDER BY exam_time DESC NULLS LAST LIMIT 1"
            )
        },
    )
    ich_rows = parse_sql_result(ich_result)
    if ich_rows:
        findings = ich_rows[0].get("exam_findings", "") or ""
        conclusion = ich_rows[0].get("exam_conclusion", "") or ""
        combined = findings + " " + conclusion

        # Extract volume (explicit mL mention)
        vol_match = re.search(
            r'(?:volume|vol)[^.]*?(\d+\.?\d*)\s*(?:mL|ml|cc|cm3)',
            combined, re.IGNORECASE,
        )
        if vol_match:
            data["ich_volume_ml"] = float(vol_match.group(1))
            data["ich_volume_method"] = "direct"
        else:
            # Try "about/approx X mL"
            simple_vol = re.search(
                r'(?:about|approx|~|≈|estimated?)\s*(?:volume|vol)?\s*(\d+\.?\d*)\s*(?:mL|ml|cc)',
                combined, re.IGNORECASE,
            )
            if simple_vol:
                data["ich_volume_ml"] = float(simple_vol.group(1))
                data["ich_volume_method"] = "direct"
            else:
                # ABC/2 from dimensions (e.g., 3.8 x 2.5 x 1.8 cm)
                dims = re.findall(
                    r'(\d+\.?\d*)\s*[x×]\s*(\d+\.?\d*)\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)',
                    combined, re.IGNORECASE,
                )
                if dims:
                    a, b, c_val = (float(d) for d in dims[-1])
                    data["ich_volume_ml"] = (a * b * c_val) / 2.0
                    data["ich_volume_method"] = "ABC/2"

        # ICH Location: deep vs lobar
        deep_kw = ['basal ganglia', 'thal', 'deep', 'brainstem',
                   'cerebell', 'putamen', 'caudate', 'globus pallidus']
        lobar_kw = ['lobar', 'cortical', 'frontal cortex',
                    'parietal cortex', 'temporal cortex', 'occipital cortex']
        cl = combined.lower()
        if any(kw in cl for kw in deep_kw):
            data["ich_location"] = "deep"
        elif any(kw in cl for kw in lobar_kw):
            data["ich_location"] = "lobar"

    # ── 3. GCS & Cognitive Impairment (from admission record) ──
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT physical_examination, past_medical_history, "
                "present_illness, document_content "
                "FROM admission_record "
                f"WHERE patient_id = '{patient_id}' "
                "LIMIT 1"
            )
        },
    )
    adm_rows = parse_sql_result(adm_result)
    if adm_rows:
        phys_exam = adm_rows[0].get("physical_examination", "") or ""
        pmh = adm_rows[0].get("past_medical_history", "") or ""
        doc_content = adm_rows[0].get("document_content", "") or ""
        all_text = phys_exam + " " + pmh + " " + doc_content

        # Explicit GCS
        gcs_match = re.search(r'GCS\s*(\d{1,2})', all_text, re.IGNORECASE)
        if not gcs_match:
            gcs_match = re.search(
                r'Glasgow\s+Coma\s+(?:Scale|Score)\s*[:=]?\s*(\d{1,2})',
                all_text, re.IGNORECASE,
            )
        if gcs_match:
            data["gcs"] = int(gcs_match.group(1))
        else:
            # Infer GCS range from clinical description
            t = all_text.lower()
            if 'comatose' in t or 'unresponsive' in t or 'no response' in t:
                data["gcs_inferred"] = '<=8'
            elif 'suppressed' in t or 'lethargic' in t or 'somnolent' in t or 'obtunded' in t or 'drowsy' in t:
                data["gcs_inferred"] = '9-13'
            elif 'alert' in t or 'awake' in t:
                if 'unable to answer orientation' in t or 'inconsistently' in t:
                    data["gcs_inferred"] = '9-13'
                elif 'oriented' in t and 'unable' not in t:
                    data["gcs_inferred"] = '>=14'
                else:
                    data["gcs_inferred"] = '9-13'
            else:
                data["gcs_inferred"] = '9-13'

        # Pre-ICH cognitive impairment
        cog_kw = ['dementia', 'alzheimer', 'cognitive impairment',
                  'cognitive decline', 'memory impairment',
                  'mild cognitive impairment', 'mci']
        negation_kw = ['no ', 'denies ', 'denied ', 'without ', 'absent ',
                       'not ', 'negative for ', 'no preexisting ',
                       'no prior ', 'no known ', 'no history of ']
        pmh_lower = (pmh + " " + doc_content).lower()
        # Check each keyword; if found, verify it is not negated in context
        cog_found = False
        for kw in cog_kw:
            idx = pmh_lower.find(kw)
            if idx >= 0:
                # Look at the 40 characters before the keyword for negation
                preceding = pmh_lower[max(0, idx - 40):idx]
                if not any(neg in preceding for neg in negation_kw):
                    cog_found = True
                    break
        data["pre_ich_cognitive_impairment"] = cog_found

    # ── 4. Double-check cognitive impairment in diagnostic records ──
    if not data["pre_ich_cognitive_impairment"]:
        cog_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT diagnosis_name FROM diagnostic_record "
                    f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                    "AND (diagnosis_name ILIKE '%dementia%' "
                    "OR diagnosis_name ILIKE '%cognitive impairment%' "
                    "OR diagnosis_name ILIKE '%Alzheimer%')"
                )
            },
        )
        cog_rows = parse_sql_result(cog_result)
        data["pre_ich_cognitive_impairment"] = len(cog_rows) > 0

    await manager.cleanup()
    return data


def calculate_func_score(data: dict) -> dict:
    """Calculate FUNC score and probability of functional independence."""
    score = 0
    details = {}

    # 1. Age
    age = data.get("age")
    if age is not None:
        age = int(age)
        age_score = 0 if age < 70 else (1 if age <= 79 else 2)
        score += age_score
        details["age"] = {"value": age, "points": age_score}
    else:
        details["age"] = {"value": "unknown", "points": "unknown"}

    # 2. ICH Volume
    ich_vol = data.get("ich_volume_ml")
    if ich_vol is not None:
        ich_vol = float(ich_vol)
        vol_score = 0 if ich_vol < 30 else (1 if ich_vol <= 60 else 2)
        score += vol_score
        details["ich_volume"] = {
            "value": ich_vol,
            "method": data.get("ich_volume_method", "direct"),
            "points": vol_score,
        }
    else:
        details["ich_volume"] = {"value": "unknown", "points": "unknown"}

    # 3. GCS
    gcs = data.get("gcs")
    gcs_inferred = data.get("gcs_inferred")
    if gcs is not None:
        gcs = int(gcs)
        gcs_score = 0 if gcs >= 14 else (1 if gcs >= 9 else 2)
        score += gcs_score
        details["gcs"] = {"value": gcs, "points": gcs_score}
    elif gcs_inferred is not None:
        if gcs_inferred == '>=14':
            gcs_score = 0
        elif gcs_inferred == '9-13':
            gcs_score = 1
        else:
            gcs_score = 2
        score += gcs_score
        details["gcs"] = {"value": f"inferred {gcs_inferred}", "points": gcs_score}
    else:
        details["gcs"] = {"value": "unknown", "points": "unknown"}

    # 4. ICH Location
    location = data.get("ich_location")
    if location == "deep":
        loc_score = 1
    elif location == "lobar":
        loc_score = 0
    else:
        loc_score = None
    if loc_score is not None:
        score += loc_score
        details["ich_location"] = {"value": location or "unknown", "points": loc_score}
    else:
        details["ich_location"] = {"value": "unknown", "points": "unknown"}

    # 5. Pre-ICH Cognitive Impairment
    cog_imp = data.get("pre_ich_cognitive_impairment")
    cog_score = 1 if cog_imp else 0
    score += cog_score
    details["pre_ich_cognitive_impairment"] = {"value": bool(cog_imp), "points": cog_score}

    # Probability mapping
    prob_map = {0: 0, 1: 3, 2: 10, 3: 26, 4: 45, 5: 62, 6: 76, 7: 86, 8: 92}
    probability = prob_map.get(score, None)

    return {
        "func_score": score,
        "probability_functional_independence_90d_percent": probability,
        "component_details": details,
    }


async def main():
    parser = argparse.ArgumentParser(description="FUNC Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=== FUNC Score Calculation for Patient {patient_id} ===")
    print()

    # Fetch patient data
    print("Fetching patient data from EHR...")
    data = await get_patient_data(patient_id)
    print(f"  Age: {data.get('age', 'Unknown')}")
    print(f"  ICH Volume: {data.get('ich_volume_ml', 'Unknown')} mL (method: {data.get('ich_volume_method', 'N/A')})")
    print(f"  ICH Location: {data.get('ich_location', 'Unknown')}")
    gcs_display = data.get('gcs') or data.get('gcs_inferred', 'Unknown')
    print(f"  GCS: {gcs_display}")
    print(f"  Pre-ICH Cognitive Impairment: {data.get('pre_ich_cognitive_impairment', 'Unknown')}")
    print()

    # Calculate FUNC score
    result = calculate_func_score(data)

    print("=== FUNC Score Results ===")
    print()
    print("Component Breakdown:")
    for component, info in result["component_details"].items():
        val = info.get('value', 'unknown')
        pts = info.get('points', 'unknown')
        extra = ''
        if component == 'ich_volume' and isinstance(val, (int, float)):
            extra = f" mL ({info.get('method', '')})"
        print(f"  {component}: value={val}{extra}, points={pts}")
    print()
    print(f"Total FUNC Score: {result['func_score']}")
    prob = result['probability_functional_independence_90d_percent']
    if prob is not None:
        print(f"Probability of Functional Independence at 90 Days: ~{prob}%")
    else:
        print("Probability of Functional Independence at 90 Days: Cannot determine (missing data)")
    print()

    # Interpretation
    s = result['func_score']
    if s <= 2:
        interp = ("LOW probability of functional independence at 90 days. "
                  "Consider goals-of-care discussions and palliative involvement.")
    elif s <= 4:
        interp = ("LOW-TO-MODERATE probability of functional independence at 90 days. "
                  "Aggressive care may be warranted but prognosis is guarded.")
    else:
        interp = ("MODERATE-TO-HIGH probability of functional independence at 90 days. "
                  "Standard care and rehabilitation pathway appropriate.")
    print(f"Interpretation: {interp}")


if __name__ == "__main__":
    asyncio.run(main())
