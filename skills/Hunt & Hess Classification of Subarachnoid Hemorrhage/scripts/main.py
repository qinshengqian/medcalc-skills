import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


# Hunt & Hess Classification definitions
HUNT_HESS_GRADES = {
    1: {
        "description": "Asymptomatic, mild headache, slight nuchal rigidity",
        "mortality_risk": "~1-5%",
    },
    2: {
        "description": "Moderate to severe headache, nuchal rigidity, no neurologic deficit other than cranial nerve palsy",
        "mortality_risk": "~5-10%",
    },
    3: {
        "description": "Drowsiness/confusion, mild focal neurologic deficit",
        "mortality_risk": "~15-25%",
    },
    4: {
        "description": "Stupor, moderate to severe hemiparesis, possible early decerebrate rigidity",
        "mortality_risk": "~30-40%",
    },
    5: {
        "description": "Deep coma, decerebrate rigidity, moribund appearance",
        "mortality_risk": "~50-80%",
    }
}


def parse_mcp_result(result):
    """Parse MCP SQL result into a list of row dicts."""
    if isinstance(result, str):
        result = json.loads(result)
    
    # Handle list format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        first_item = result[0]
        if isinstance(first_item, dict) and "result" in first_item:
            return first_item["result"]
        else:
            return result
    
    # Handle dict format: {"result": [...]}
    if isinstance(result, dict) and "result" in result:
        return result["result"]
    
    return []


def classify_hunt_hess(clinical_text: str) -> dict:
    """
    Classify the patient's Hunt & Hess grade based on clinical text from the EHR.
    
    The classification follows a hierarchical approach - we check for the most
    severe findings first and work backwards.
    
    Grade V: Deep coma, decerebrate rigidity, moribund
    Grade IV: Stupor, moderate-severe hemiparesis
    Grade III: Drowsiness/confusion, mild focal deficit
    Grade II: Moderate-severe headache, nuchal rigidity, no deficit (except CN palsy)
    Grade I: Asymptomatic, mild headache, slight nuchal rigidity
    """
    text = clinical_text.lower()
    
    # Initialize clinical feature flags
    features = {
        "deep_coma": False,
        "moribund": False,
        "decerebrate_rigidity": False,
        "stupor": False,
        "moderate_severe_hemiparesis": False,
        "early_decerebrate": False,
        "drowsiness_confusion": False,
        "mild_focal_deficit": False,
        "severe_headache": False,
        "nuchal_rigidity": False,
        "mild_headache": False,
        "asymptomatic": False,
    }
    
    # Detect deep coma / Grade V features
    if re.search(r'deep coma|comatose|gcs\s*[=:]?\s*3\b', text):
        features["deep_coma"] = True
    if re.search(r'moribund', text):
        features["moribund"] = True
    if re.search(r'decerebrate rigidity|decerebrate posturing', text):
        features["decerebrate_rigidity"] = True
    
    # Detect stupor / Grade IV features
    if re.search(r'\bstupor\b|\bstuporous\b', text):
        features["stupor"] = True
    if re.search(r'hemiparesis|hemiplegia|arm.*\d/5|leg.*\d/5|weakness.*right|weakness.*left|paresis', text):
        # Check if it's moderate to severe (motor score <=4 or explicit grades like 2/5, 3/5)
        if re.search(r'[12]/5|0/5|hemiplegia|severe (?:hemiparesis|weakness)|moderate (?:hemiparesis|weakness)', text):
            features["moderate_severe_hemiparesis"] = True
        else:
            features["mild_focal_deficit"] = True
    if re.search(r'early decerebrate', text) and not features["decerebrate_rigidity"]:
        features["early_decerebrate"] = True
    
    # Detect drowsiness/confusion / Grade III features
    if re.search(r'\bdrowsy\b|\bdrowsiness\b|\bconfusion\b|\bconfused\b|\blethargic\b|\blethargy\b', text):
        features["drowsiness_confusion"] = True
    if re.search(r'mild (?:focal )?(?:deficit|weakness|hemiparesis)', text):
        features["mild_focal_deficit"] = True
    
    # Detect Grade II features
    if re.search(r'severe headache|thunderclap headache|worst headache|moderate.*headache', text):
        features["severe_headache"] = True
    if re.search(r'nuchal rigidity|neck stiffness|meningismus|meningeal signs', text):
        features["nuchal_rigidity"] = True
    
    # Detect Grade I features
    if re.search(r'mild headache|slight nuchal', text):
        features["mild_headache"] = True
    if re.search(r'asymptomatic|no (?:neurologic|neurological) deficit', text):
        features["asymptomatic"] = True
    
    # Apply hierarchical classification (check most severe first)
    # Grade V: Deep coma, decerebrate rigidity, moribund
    if features["deep_coma"] or features["moribund"] or features["decerebrate_rigidity"]:
        grade = 5
        reasoning = "Patient presents with features of Grade V: "
        reasons = []
        if features["deep_coma"]:
            reasons.append("deep coma")
        if features["moribund"]:
            reasons.append("moribund appearance")
        if features["decerebrate_rigidity"]:
            reasons.append("decerebrate rigidity")
        reasoning += ", ".join(reasons)
    
    # Grade IV: Stupor, moderate-severe hemiparesis, early decerebrate
    elif features["stupor"] or features["moderate_severe_hemiparesis"] or features["early_decerebrate"]:
        grade = 4
        reasoning = "Patient presents with features of Grade IV: "
        reasons = []
        if features["stupor"]:
            reasons.append("stupor")
        if features["moderate_severe_hemiparesis"]:
            reasons.append("moderate to severe hemiparesis")
        if features["early_decerebrate"]:
            reasons.append("early decerebrate rigidity")
        reasoning += ", ".join(reasons)
    
    # Grade III: Drowsiness/confusion with mild focal deficit
    elif features["drowsiness_confusion"] or features["mild_focal_deficit"]:
        grade = 3
        reasoning = "Patient presents with features of Grade III: "
        reasons = []
        if features["drowsiness_confusion"]:
            reasons.append("drowsiness/confusion")
        if features["mild_focal_deficit"]:
            reasons.append("mild focal neurologic deficit")
        reasoning += ", ".join(reasons)
    
    # Grade II: Moderate-severe headache, nuchal rigidity, no major deficit
    elif features["severe_headache"] and features["nuchal_rigidity"]:
        grade = 2
        reasoning = "Patient presents with features of Grade II: moderate to severe headache with nuchal rigidity and no significant neurologic deficit other than possible cranial nerve palsy"
    
    # Grade I: Mild headache, slight nuchal rigidity, asymptomatic
    else:
        grade = 1
        reasoning = "Patient presents with features of Grade I: asymptomatic or mild headache with slight nuchal rigidity"
    
    return {
        "grade": grade,
        "grade_description": HUNT_HESS_GRADES[grade]["description"],
        "mortality_risk": HUNT_HESS_GRADES[grade]["mortality_risk"],
        "reasoning": reasoning,
        "detected_features": {k: v for k, v in features.items() if v}
    }


async def main(patient_id: str):
    """Main function to calculate Hunt & Hess grade for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    # Query admission record for clinical data
    sql_query = f"""
    SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record 
    WHERE patient_id = '{patient_id}' 
    LIMIT 5;
    """
    
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )
    
    rows = parse_mcp_result(result)
    
    if not rows:
        print(f"No admission record found for patient {patient_id}")
        await manager.cleanup()
        return
    
    # Combine all clinical text for analysis
    clinical_text = ""
    for row in rows:
        clinical_text += " " + (row.get("chief_complaints") or "")
        clinical_text += " " + (row.get("present_illness") or "")
        clinical_text += " " + (row.get("physical_examination") or "")
        clinical_text += " " + (row.get("admission_diagnosis") or "")
        clinical_text += " " + (row.get("initial_diagnosis") or "")
    
    # Also query diagnostic records
    diag_query = f"""
    SELECT diagnosis_name, main_flag 
    FROM diagnostic_record 
    WHERE patient_id = '{patient_id}' 
    LIMIT 10;
    """
    
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )
    
    diag_rows = parse_mcp_result(diag_result)
    for row in diag_rows:
        clinical_text += " " + (row.get("diagnosis_name") or "")
    
    # Classify Hunt & Hess grade
    classification = classify_hunt_hess(clinical_text)
    
    # Output results
    print("=" * 60)
    print("HUNT & HESS CLASSIFICATION OF SUBARACHNOID HEMORRHAGE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"\nHunt & Hess Grade: {classification['grade']}")
    print(f"Grade Description: {classification['grade_description']}")
    print(f"Estimated Mortality Risk: {classification['mortality_risk']}")
    print(f"\nReasoning: {classification['reasoning']}")
    print(f"\nDetected Clinical Features: {json.dumps(classification['detected_features'], indent=2)}")
    print("=" * 60)
    
    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Hunt & Hess Classification for SAH")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to query")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
