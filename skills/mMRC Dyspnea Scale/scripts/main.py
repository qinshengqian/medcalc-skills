#!/usr/bin/env python3
"""
mMRC (Modified Medical Research Council) Dyspnea Scale Calculator

Determines the mMRC dyspnea grade (0-4) based on patient clinical records,
assessing baseline functional limitation due to breathlessness.

Scale:
  Grade 0: Breathless only with strenuous exercise
  Grade 1: Short of breath when hurrying on level ground or walking up a slight hill
  Grade 2: Walks slower than peers on level ground due to breathlessness, or stops
           for breath when walking at own pace on level ground
  Grade 3: Stops for breath after walking ~100 yards or a few minutes on level ground
  Grade 4: Too breathless to leave the house or breathless when dressing/undressing
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


# mMRC grade definitions
MMRC_GRADES = {
    0: "I only get breathless with strenuous exercise",
    1: "I get short of breath when hurrying on level ground or walking up a slight hill",
    2: "I walk slower than people of the same age on level ground because of breathlessness, "
       "or I have to stop for breath when walking at my own pace on level ground",
    3: "I stop for breath after walking about 100 yards (or after a few minutes) on level ground",
    4: "I am too breathless to leave the house or I am breathless when dressing/undressing",
}


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution results into a list of record dicts."""
    if result is None:
        return []
    
    # If it's already a list, extract result field if present
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            inner = result[0]["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            elif isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        return parsed
                    return [parsed]
                except json.JSONDecodeError:
                    return [{"raw": inner}]
        return result
    
    # If it's a string, try parsing as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                    inner = parsed[0]["result"]
                    if isinstance(inner, list):
                        return inner
                    return [inner]
                return parsed
            return [parsed]
        except json.JSONDecodeError:
            return [{"raw": result}]
    
    # If it's a dict
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                return inner
            return [inner]
        return [result]
    
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for patient clinical data relevant to mMRC scoring."""
    
    # Query admission record for clinical notes
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, chief_complaints, present_illness, past_medical_history,
                   personal_history, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    
    admission_rows = parse_mcp_result(admission_result)
    admission_data = admission_rows[0] if admission_rows else {}
    
    # Query for additional clinical details from examination reports (including 6MWT)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            LIMIT 5
            """
        }
    )
    
    exam_data = parse_mcp_result(exam_result)
    
    # Query spirometry / lung function data
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, reference_range
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%fev%' OR test_item_name ILIKE '%eosin%')
            LIMIT 10
            """
        }
    )
    
    lab_data = parse_mcp_result(lab_result)
    
    return {
        "admission": admission_data,
        "examinations": exam_data,
        "laboratory": lab_data,
    }


def analyze_mmrc_score(clinical_data: dict) -> dict:
    """
    Analyze clinical data to determine the mMRC dyspnea grade.
    
    Uses keyword analysis of clinical notes along with supporting clinical
    indicators (FEV1 severity, home oxygen use, chronic CO2 retention) to
    estimate the patient's baseline mMRC score.
    """
    
    # Combine all clinical text for analysis
    text_fields = []
    admission = clinical_data.get("admission", {})
    
    for field in ["chief_complaints", "present_illness", "past_medical_history", 
                   "personal_history", "physical_examination", "admission_diagnosis"]:
        val = admission.get(field, "")
        if val:
            text_fields.append(str(val))
    
    for exam in clinical_data.get("examinations", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val))
    
    combined_text = " ".join(text_fields).lower()
    
    # Supporting clinical indicators
    fev1_predicted = None
    has_chronic_co2_retention = False
    on_home_oxygen = False
    
    # Check for FEV1 data
    if "fev1" in combined_text or "fev" in combined_text:
        import re
        fev1_match = re.search(r'fev1?\s*(\d+)\s*percent', combined_text)
        if fev1_match:
            fev1_predicted = int(fev1_match.group(1))
    
    # Check for chronic CO2 retention (handle various text formats)
    co2_patterns = ["chronic co2 retention", "co2 retention", "chronic hypercapnia", 
                     "chronic respiratory failure", "chronic co2", "hypercapnic",
                     "chronic carbon dioxide retention"]
    if any(kw in combined_text for kw in co2_patterns):
        has_chronic_co2_retention = True
    
    # Check for home oxygen use
    o2_patterns = ["home oxygen", "home o2", "chronic oxygen", "long-term oxygen",
                   "longterm oxygen", "supplemental oxygen at home", "home nasal cannula"]
    if any(kw in combined_text for kw in o2_patterns):
        on_home_oxygen = True
    
    # Check for 6-minute walk test data
    six_min_walk_distance = None
    import re
    sixmwt_match = re.search(r'(\d+)\s*m\s*\(\d+\s*ft\).*walk|walk.*?(\d+)\s*m|distance walked[:\s]*(\d+)', combined_text)
    if sixmwt_match:
        for grp in sixmwt_match.groups():
            if grp:
                six_min_walk_distance = int(grp)
                break
    # Try simpler pattern
    if six_min_walk_distance is None:
        sixmwt_match2 = re.search(r'distance walked[:\s]*(\d+)\s*m', combined_text)
        if sixmwt_match2:
            six_min_walk_distance = int(sixmwt_match2.group(1))
    if six_min_walk_distance is None:
        sixmwt_match3 = re.search(r'(\d+)\s*m\s*\(\d+\s*ft\)', combined_text)
        if sixmwt_match3:
            six_min_walk_distance = int(sixmwt_match3.group(1))
    
    # mMRC scoring logic based on keyword analysis
    # Grade 4 keywords: housebound, breathless at rest, dressing, undressing, cannot leave
    grade4_keywords = ["too breathless to leave", "breathless when dressing", "breathless at rest",
                       "cannot leave the house", "housebound", "bedbound due to breathlessness"]
    
    # Grade 3 keywords: 100 yards, few minutes, stops frequently on level ground
    grade3_keywords = ["100 yards", "100 metres", "few minutes on level", "stops after walking",
                       "stop after a few minutes", "cannot walk more than", "severely limited",
                       "markedly limited"]
    
    # Grade 2 keywords: slower than peers, stop for breath on level ground, exertional dyspnea
    grade2_keywords = ["slower than", "stop for breath when walking", "walk slower",
                       "short of breath with exertion", "exertional dyspnea", "dyspnea on exertion",
                       "short of breath with walking", "breathless walking", "dyspnea with exertion",
                       "gets short of breath with exertion"]
    
    # Grade 1 keywords: hurrying, hills, inclines, stairs
    grade1_keywords = ["hurrying", "up a hill", "uphill", "up stairs", "walking up a slight hill",
                       "short of breath on hills", "inclines"]
    
    # Determine score
    mmrc_score = 0
    evidence = []
    
    # Check from highest to lowest grade
    for kw in grade4_keywords:
        if kw in combined_text:
            mmrc_score = 4
            evidence.append(f"Grade 4 keyword found: '{kw}'")
            break
    
    if mmrc_score < 4:
        for kw in grade3_keywords:
            if kw in combined_text:
                mmrc_score = 3
                evidence.append(f"Grade 3 keyword found: '{kw}'")
                break
    
    if mmrc_score < 3:
        for kw in grade2_keywords:
            if kw in combined_text:
                mmrc_score = 2
                evidence.append(f"Grade 2 keyword found: '{kw}'")
                break
    
    if mmrc_score < 2:
        for kw in grade1_keywords:
            if kw in combined_text:
                mmrc_score = 1
                evidence.append(f"Grade 1 keyword found: '{kw}'")
                break
    
    # If no specific keywords found, use supporting clinical indicators
    if mmrc_score == 0 and (has_chronic_co2_retention or on_home_oxygen or (fev1_predicted is not None and fev1_predicted < 50)):
        # Chronic CO2 retention and home oxygen suggest at least Grade 2
        # FEV1 < 50% predicted correlates with at least moderate functional limitation
        if on_home_oxygen:
            mmrc_score = 2
            evidence.append("Home oxygen use suggests at least Grade 2")
        elif has_chronic_co2_retention:
            mmrc_score = 2
            evidence.append("Chronic CO2 retention suggests at least Grade 2")
        elif fev1_predicted is not None and fev1_predicted < 50:
            mmrc_score = 2
            evidence.append(f"FEV1 {fev1_predicted}% predicted (<50%) suggests at least Grade 2")
    
    # 6MWT interpretation: <350m indicates significant functional limitation
    # A distance of 274m suggests moderate-to-severe limitation consistent with mMRC 2-3
    if six_min_walk_distance is not None:
        if six_min_walk_distance < 200:
            if mmrc_score < 3:
                mmrc_score = 3
                evidence.append(f"6MWT distance {six_min_walk_distance}m (<200m) suggests Grade 3")
        elif six_min_walk_distance < 350:
            if mmrc_score < 2:
                mmrc_score = 2
                evidence.append(f"6MWT distance {six_min_walk_distance}m (<350m) suggests Grade 2")
    
    # If the patient presents with moderate respiratory distress and speaks in short phrases,
    # this supports at least Grade 2 at baseline (since exacerbation adds to baseline)
    if mmrc_score < 2 and any(kw in combined_text for kw in ["speaking in short phrases", "moderate respiratory distress"]):
        mmrc_score = max(mmrc_score, 2)
        evidence.append("Presentation with moderate respiratory distress / speaking in short phrases supports baseline mMRC ≥2")
    
    # Check for 'reduced functional capacity' or 'symptomatic COPD' in exam conclusions
    if mmrc_score < 2 and any(kw in combined_text for kw in ["functional capacity reduced", "symptomatic copd", 
                                                                "reduced functional capacity", "reduced exercise capacity"]):
        mmrc_score = max(mmrc_score, 2)
        evidence.append("Reduced functional capacity / symptomatic COPD noted on examination supports mMRC ≥2")
    
    if not evidence:
        evidence.append("No specific dyspnea descriptors found; defaulting to Grade 0")
    
    return {
        "mmrc_score": mmrc_score,
        "mmrc_description": MMRC_GRADES[mmrc_score],
        "evidence": evidence,
        "supporting_indicators": {
            "fev1_predicted": fev1_predicted,
            "chronic_co2_retention": has_chronic_co2_retention,
            "home_oxygen": on_home_oxygen,
            "six_min_walk_distance": six_min_walk_distance,
        },
    }


async def main_async(patient_id: str):
    """Main async function to compute mMRC score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Get patient data
        clinical_data = await get_patient_data(patient_id, manager)
        
        # Analyze mMRC score
        result = analyze_mmrc_score(clinical_data)
        
        # Output
        print("=" * 60)
        print("mMRC (Modified Medical Research Council) Dyspnea Scale")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"\nmMRC Score: {result['mmrc_score']}")
        print(f"Description: {result['mmrc_description']}")
        print(f"\nEvidence:")
        for e in result['evidence']:
            print(f"  - {e}")
        print(f"\nSupporting Clinical Indicators:")
        indicators = result['supporting_indicators']
        print(f"  FEV1 % Predicted: {indicators['fev1_predicted']}")
        print(f"  Chronic CO2 Retention: {indicators['chronic_co2_retention']}")
        print(f"  Home Oxygen Use: {indicators['home_oxygen']}")
        print(f"  6-Min Walk Distance: {indicators.get('six_min_walk_distance', 'N/A')} m")
        print("\nInterpretation:")
        if result['mmrc_score'] >= 2:
            print("  mMRC ≥2: More symptomatic. Consider pulmonary rehabilitation.")
            print("  This patient meets the threshold for GOLD 'more symptoms' category.")
        else:
            print("  mMRC 0-1: Less symptomatic. Continue current management.")
        print("=" * 60)
        
    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="mMRC Dyspnea Scale Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
