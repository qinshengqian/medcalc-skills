#!/usr/bin/env python3
"""
Aortic Dissection Detection Risk Score (ADD-RS) Calculator

Calculates the ADD-RS based on patient data from the EHR database.
Score range: 0-3 across three categories:
  1. Predisposing Conditions (max 1 point)
  2. Pain Features (max 1 point)
  3. Examination Features (max 1 point)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP.
    
    Handles the nested result format: [{'sql_id': 0, 'result': [...actual rows...]}]
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        parsed = json.loads(result) if isinstance(result, str) else result
        
        # Handle nested format: [{'sql_id': 0, 'result': [...actual rows...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    return json.loads(inner)
                elif isinstance(inner, list):
                    return inner
        # Handle simple dict format: {'result': [...]}
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                return json.loads(inner)
            elif isinstance(inner, list):
                return inner
        return parsed
    finally:
        await manager.cleanup()


def check_predisposing_conditions(past_medical_history: str, family_history: str, diagnoses: list) -> dict:
    """Check Category 1 - Predisposing Conditions (max 1 point)."""
    findings = {
        "marfan_or_connective_tissue_disease": False,
        "family_history_aortic_disease": False,
        "aortic_valve_disease": False,
        "thoracic_aortic_aneurysm": False,
        "recent_aortic_manipulation": False,
        "score": 0
    }
    
    # Combine all text for searching
    all_text = " ".join([
        past_medical_history or "",
        family_history or "",
        " ".join(d.get("diagnosis_name", "") for d in diagnoses)
    ]).lower()
    
    # Marfan syndrome or connective tissue disease
    if any(kw in all_text for kw in ["marfan", "connective tissue", "ehlers-danlos", "loeys-dietz"]):
        findings["marfan_or_connective_tissue_disease"] = True
    
    # Family history of aortic disease (specifically aortic, not general cardiovascular)
    fh_text = (family_history or "").lower()
    if any(kw in fh_text for kw in ["aortic", "aorta", "dissection", "aneurysm"]):
        findings["family_history_aortic_disease"] = True
    
    # Known aortic valve disease
    if any(kw in all_text for kw in ["aortic valve", "aortic stenosis", "aortic regurgitation", "aortic insufficiency", "bicuspid aortic"]):
        findings["aortic_valve_disease"] = True
    
    # Known thoracic aortic aneurysm
    if any(kw in all_text for kw in ["thoracic aortic aneurysm", "aortic aneurysm", "ascending aortic", "descending aortic aneurysm"]):
        findings["thoracic_aortic_aneurysm"] = True
    
    # Recent aortic manipulation
    if any(kw in all_text for kw in ["aortic surgery", "aortic catheterization", "cardiac surgery", "aortic valve replacement", "cabg", "stent graft"]):
        # Check for recency - be conservative, flag if mentioned
        findings["recent_aortic_manipulation"] = True
    
    if any(findings.values()):
        findings["score"] = 1
    
    return findings


def check_pain_features(chief_complaints: str, present_illness: str) -> dict:
    """Check Category 2 - Pain Features (max 1 point)."""
    findings = {
        "abrupt_or_sudden_onset": False,
        "severe_intensity": False,
        "tearing_or_ripping": False,
        "score": 0
    }
    
    # Combine text for searching
    pain_text = " ".join([chief_complaints or "", present_illness or ""]).lower()
    
    # Abrupt or sudden onset
    if any(kw in pain_text for kw in ["abrupt", "sudden"]):
        findings["abrupt_or_sudden_onset"] = True
    
    # Severe intensity
    if any(kw in pain_text for kw in ["severe", "worst", "excruciating"]):
        findings["severe_intensity"] = True
    
    # Tearing or ripping quality
    if any(kw in pain_text for kw in ["tearing", "ripping", "shearing", "lancinating"]):
        findings["tearing_or_ripping"] = True
    
    if any([findings["abrupt_or_sudden_onset"], findings["severe_intensity"], findings["tearing_or_ripping"]]):
        findings["score"] = 1
    
    return findings


def check_examination_features(physical_examination: str, sbp: float = None) -> dict:
    """Check Category 3 - Examination Features (max 1 point)."""
    findings = {
        "pulse_deficit": False,
        "bp_differential_gt20": False,
        "focal_neurological_deficit": False,
        "hypotension_shock_syncope": False,
        "score": 0
    }
    
    exam_text = (physical_examination or "").lower()
    
    # Pulse deficit (absent or diminished pulse)
    # Check if pulses are explicitly noted as symmetric (negative finding)
    if "pulse deficit" in exam_text or "diminished pulse" in exam_text or "absent pulse" in exam_text:
        findings["pulse_deficit"] = True
    # If pulses are symmetric, this is explicitly negative
    
    # Blood pressure differential >20 mmHg between arms
    if any(kw in exam_text for kw in ["bp differential", "blood pressure differential", "pressure difference"]):
        # Try to extract any numeric differential
        pass  # Would need more specific data
    
    # Focal neurological deficit
    if any(kw in exam_text for kw in ["neurological deficit", "focal neuro", "hemiparesis", "hemiplegia", "paraplegia", "stroke"]):
        findings["focal_neurological_deficit"] = True
    
    # Hypotension (SBP <90), shock, or syncope
    if sbp is not None and sbp < 90:
        findings["hypotension_shock_syncope"] = True
    if any(kw in exam_text for kw in ["shock", "syncope", "hypotension"]):
        findings["hypotension_shock_syncope"] = True
    
    if any([findings["pulse_deficit"], findings["bp_differential_gt20"], 
            findings["focal_neurological_deficit"], findings["hypotension_shock_syncope"]]):
        findings["score"] = 1
    
    return findings


def extract_sbp(physical_examination: str) -> float:
    """Extract systolic blood pressure from physical examination text."""
    if not physical_examination:
        return None
    # Look for patterns like 'BP 108/--' or 'BP 108/' or 'SBP 108'
    match = re.search(r'(?:BP|SBP|blood pressure)\s*(\d+)', physical_examination, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


async def calculate_add_rs(patient_id: str) -> dict:
    """Calculate ADD-RS for a given patient."""
    
    # Query admission record
    admission_query = f"""
    SELECT chief_complaints, present_illness, past_medical_history, family_history, 
           physical_examination
    FROM admission_record 
    WHERE patient_id = '{patient_id}' AND is_valid = true 
    ORDER BY create_time DESC LIMIT 1
    """
    admission_data = await execute_sql(admission_query)
    
    if not admission_data:
        return {"error": f"No admission record found for patient {patient_id}"}
    
    record = admission_data[0] if isinstance(admission_data, list) else admission_data
    chief_complaints = record.get("chief_complaints", "")
    present_illness = record.get("present_illness", "")
    past_medical_history = record.get("past_medical_history", "")
    family_history = record.get("family_history", "")
    physical_examination = record.get("physical_examination", "")
    
    # Query diagnostic records
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_class_name 
    FROM diagnostic_record 
    WHERE patient_id = '{patient_id}' AND is_valid = true 
    ORDER BY diagnosis_time DESC
    """
    diagnoses = await execute_sql(diag_query)
    if not isinstance(diagnoses, list):
        diagnoses = [diagnoses] if diagnoses else []
    
    # Extract SBP from physical examination
    sbp = extract_sbp(physical_examination)
    
    # Category 1: Predisposing Conditions
    cat1 = check_predisposing_conditions(past_medical_history, family_history, diagnoses)
    
    # Category 2: Pain Features
    cat2 = check_pain_features(chief_complaints, present_illness)
    
    # Category 3: Examination Features
    cat3 = check_examination_features(physical_examination, sbp)
    
    # Total score
    total_score = cat1["score"] + cat2["score"] + cat3["score"]
    
    # Risk category
    if total_score == 0:
        risk_category = "Low"
    elif total_score == 1:
        risk_category = "Intermediate"
    else:
        risk_category = "High"
    
    result = {
        "patient_id": patient_id,
        "add_rs_score": total_score,
        "risk_category": risk_category,
        "category_1_predisposing_conditions": {
            "score": cat1["score"],
            "details": {k: v for k, v in cat1.items() if k != "score"}
        },
        "category_2_pain_features": {
            "score": cat2["score"],
            "details": {k: v for k, v in cat2.items() if k != "score"}
        },
        "category_3_examination_features": {
            "score": cat3["score"],
            "details": {k: v for k, v in cat3.items() if k != "score"}
        },
        "interpretation": {
            0: "Low risk - Aortic dissection unlikely; consider alternative diagnoses",
            1: "Intermediate risk - Cannot rule out dissection; consider D-dimer and/or imaging",
            2: "High risk - High suspicion; emergent imaging (CT angiography) required",
            3: "High risk - High suspicion; emergent imaging (CT angiography) required"
        }.get(total_score, "Unknown")
    }
    
    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate ADD-RS for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    
    result = asyncio.run(calculate_add_rs(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()