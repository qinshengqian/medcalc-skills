#!/usr/bin/env python3
"""
Immune-Related Adverse Events for GI Toxicity - Colitis Grading

Grades severity of immune-related colitis/diarrhea secondary to immune
checkpoint inhibitor or immune effector cell therapy using CTCAE v5.0
criteria as adapted by ASCO/NCCN guidelines.

Grading:
  Grade 1: <4 stools/day above baseline; asymptomatic or mild symptoms
  Grade 2: 4-6 stools/day above baseline; abdominal pain; blood in stool
           without hemodynamic changes; limiting instrumental ADL
  Grade 3: >=7 stools/day above baseline; incontinence; hemodynamic
           collapse; hospitalization indicated; limiting self-care ADL
  Grade 4: Life-threatening consequences; urgent intervention indicated
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP tool result into a list of row dicts.
    
    Handles the nested structure where MCP returns: [{"sql_id": 0, "result": [...actual rows...]}]
    """
    parsed = result
    
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    
    # If it's a list with sql_id/result structure
    if isinstance(parsed, list):
        rows = []
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                # Unpack the nested result
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
                else:
                    rows.append(inner)
            else:
                rows.append(item)
        return rows
    
    # If it's a dict with 'result' key
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, list):
            # Check if inner also has sql_id/result nesting
            final_rows = []
            for item in inner:
                if isinstance(item, dict) and "result" in item:
                    nested = item["result"]
                    if isinstance(nested, list):
                        final_rows.extend(nested)
                    else:
                        final_rows.append(nested)
                else:
                    final_rows.append(item)
            return final_rows
        return [inner]
    
    return []


async def fetch_all_clinical_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant clinical data from the EHR."""
    data = {
        "admission": [],
        "diagnostics": [],
        "vital_signs": [],
        "stool_freq": [],
    }

    # 1. Admission record - GI symptoms and clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination,
                   admission_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY admission_time DESC LIMIT 5
            """
        }
    )
    data["admission"] = parse_mcp_result(admit_result)

    # 2. Diagnostic records for colitis/diarrhea diagnoses
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY diagnosis_time DESC LIMIT 10
            """
        }
    )
    data["diagnostics"] = parse_mcp_result(dx_result)

    # 3. Vital signs - stool frequency from vital_signs if available
    stool_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT defecate_frequency, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
              AND defecate_frequency IS NOT NULL
            ORDER BY measure_time DESC LIMIT 10
            """
        }
    )
    data["stool_freq"] = parse_mcp_result(stool_result)

    # 4. Vital signs - hemodynamics
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT temperature, pulse, systolic_pressure, diastolic_pressure,
                   measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY measure_time DESC LIMIT 5
            """
        }
    )
    data["vital_signs"] = parse_mcp_result(vs_result)

    return data


def extract_stool_frequency(data: dict) -> tuple:
    """
    Extract current and baseline stool frequency from clinical data.
    Returns (current_stools_per_day, baseline_stools_per_day).
    """
    current = None
    baseline = None

    # First try vital_signs defecate_frequency
    if data["stool_freq"]:
        try:
            freq_str = str(data["stool_freq"][0].get("defecate_frequency", ""))
            nums = re.findall(r'(\d+(?:\.d+)?)', freq_str)
            if nums:
                current = float(nums[0])
        except (ValueError, IndexError):
            pass

    # Collect all clinical text
    all_texts = []
    for record in data["admission"]:
        for field in ["present_illness", "chief_complaints", "physical_examination",
                      "admission_diagnosis", "document_content"]:
            val = record.get(field, "") or ""
            if val:
                all_texts.append(val)

    for record in data["diagnostics"]:
        val = record.get("diagnosis_name", "") or ""
        if val:
            all_texts.append(val)

    combined = " ".join(all_texts).lower()

    # Flag to track if the stool number represents "above baseline" directly
    stools_are_above_baseline = False

    # Pattern: "X-Y stools/day over/above baseline" (range format, e.g., "7-8 stools/day over baseline")
    match = re.search(
        r'(\d+)\s*-\s*(\d+)\s+stools?\s*/\s*day\s+(?:over|above)\s+baseline',
        combined
    )
    if match and current is None:
        current = float(match.group(2))  # Use the upper end of range
        baseline = 0.0  # "over baseline" means the number IS the increase above baseline
        stools_are_above_baseline = True

    # Pattern: "X stools/day over/above baseline" (single number)
    if current is None:
        match = re.search(
            r'(\d+)\s+stools?\s*/\s*day\s+(?:over|above)\s+baseline',
            combined
        )
        if match:
            current = float(match.group(1))
            baseline = 0.0
            stools_are_above_baseline = True

    # Try to parse from clinical text if not already found
    if current is None or (baseline is None and not stools_are_above_baseline):
        # Pattern: "stools increased to X/day from baseline Y/day"
        match = re.search(
            r'stools\s+increased\s+to\s+(\d+)\s*/\s*day\s+from\s+baseline\s+(\d+)\s*/\s*day',
            combined
        )
        if match:
            current = float(match.group(1))
            baseline = float(match.group(2))

    if current is None:
        # Pattern: "increased to X/day" or "up to X/day"
        match = re.search(
            r'(?:increased|up)\s+to\s+(\d+)\s*/\s*day',
            combined
        )
        if match:
            current = float(match.group(1))

    if current is None:
        # Broader: find all X/day patterns and use the largest one near stool/diarrhea keywords
        if "stool" in combined or "diarrhea" in combined or "bowel" in combined:
            # Find all X/day numbers
            all_day_matches = re.findall(r'(\d+)\s*/\s*day', combined)
            if all_day_matches:
                # Use the largest value as current (likely the increased frequency)
                current = float(max(all_day_matches, key=int))

    if baseline is None and not stools_are_above_baseline:
        # Pattern: "baseline of X/day" or "baseline X/day"
        match = re.search(
            r'baseline\s+(?:of\s+)?(\d+)\s*/?\s*(?:day|d|daily|times)?',
            combined
        )
        if match:
            baseline = float(match.group(1))

    if baseline is None and not stools_are_above_baseline:
        # Pattern: "from baseline" or "baseline of" followed by number
        match = re.search(
            r'baseline(?:\s+of)?\s+(\d+)',
            combined
        )
        if match:
            baseline = float(match.group(1))

    if baseline is None and not stools_are_above_baseline:
        # If we found multiple X/day values, the smaller one might be baseline
        all_day_matches = re.findall(r'(\d+)\s*/\s*day', combined)
        if len(all_day_matches) >= 2 and current is not None:
            nums = [float(x) for x in all_day_matches]
            baseline = min(nums)
        else:
            baseline = 1.0  # Default baseline

    if current is None:
        current = baseline  # No increase detected

    # If stools_are_above_baseline, current already represents the increase
    # Set baseline to 0 so that stools_above_baseline = current - 0 = current
    if stools_are_above_baseline:
        baseline = 0.0

    return current, baseline


def assess_clinical_features(data: dict) -> dict:
    """Assess clinical features from clinical text for colitis grading."""
    # Collect all clinical text
    all_texts = []
    for record in data["admission"]:
        for field in ["present_illness", "chief_complaints", "physical_examination",
                      "admission_diagnosis", "document_content"]:
            val = record.get(field, "") or ""
            if val:
                all_texts.append(val)

    for record in data["diagnostics"]:
        val = record.get("diagnosis_name", "") or ""
        if val:
            all_texts.append(val)

    text = " ".join(all_texts).lower()

    features = {
        "blood_in_stool": False,
        "abdominal_pain": False,
        "severe_abdominal_pain": False,
        "peritoneal_signs": False,
        "incontinence": False,
        "hemodynamic_collapse_gi": False,
        "limiting_instrumental_adl": False,
        "limiting_self_care_adl": False,
    }

    # Blood in stool - check negatives first
    if any(term in text for term in ["without blood", "no blood", "non-bloody", "no hematochezia"]):
        features["blood_in_stool"] = False
    elif any(term in text for term in ["blood in stool", "hematochezia", "bloody stool", "melena"]):
        features["blood_in_stool"] = True
    elif "blood" in text and ("stool" in text or "bowel" in text or "diarrhea" in text):
        features["blood_in_stool"] = True

    # Abdominal pain
    if any(term in text for term in ["non-tender", "nontender", "soft and non-tender",
                                      "abdomen is soft", "no abdominal pain",
                                      "no tenderness", "abdomen soft"]):
        features["abdominal_pain"] = False
        features["severe_abdominal_pain"] = False
    elif any(term in text for term in ["severe abdominal", "severe pain"]):
        features["severe_abdominal_pain"] = True
        features["abdominal_pain"] = True
    elif any(term in text for term in ["abdominal pain", "abdominal tenderness",
                                       "abdo pain", "abdomen tender",
                                       "abdominal discomfort", "ruq discomfort",
                                       "luq discomfort", "epigastric discomfort",
                                       "diffuse abdominal tenderness", "abdominal tenderness",
                                       "mild discomfort", "tenderness"]):
        features["abdominal_pain"] = True

    # Peritoneal signs
    if any(term in text for term in ["peritoneal sign", "rebound tenderness", "guarding"]):
        features["peritoneal_signs"] = True

    # Incontinence
    if any(term in text for term in ["without incontinence", "no incontinence"]):
        features["incontinence"] = False
    elif any(term in text for term in ["fecal incontinence", "incontinence"]):
        features["incontinence"] = True

    # Hemodynamic collapse from GI
    if any(term in text for term in ["hemodynamic collapse", "shock from gi",
                                      "gi hemorrhage with instability"]):
        features["hemodynamic_collapse_gi"] = True

    return features


def grade_colitis(stools_above_baseline: float, clinical_features: dict) -> dict:
    """
    Grade immune-related colitis based on CTCAE v5.0 / ASCO criteria.

    Parameters:
        stools_above_baseline: Number of stools per day above baseline
        clinical_features: Dictionary of clinical feature flags

    Returns:
        Dictionary with grade, description, and management recommendations
    """
    findings = []
    grade = 1
    description = ""
    management = ""

    # Document findings
    findings.append(f"Stool frequency: {stools_above_baseline:.0f} above baseline per day")

    if clinical_features.get("blood_in_stool"):
        findings.append("Blood in stool present")
    else:
        findings.append("No blood in stool")

    if clinical_features.get("severe_abdominal_pain"):
        findings.append("Severe abdominal pain with possible peritoneal signs")
    elif clinical_features.get("abdominal_pain"):
        findings.append("Abdominal pain present")
    else:
        findings.append("No significant abdominal pain (abdomen soft, non-tender)")

    if clinical_features.get("incontinence"):
        findings.append("Fecal incontinence present")
    else:
        findings.append("No fecal incontinence")

    if clinical_features.get("hemodynamic_collapse_gi"):
        findings.append("Hemodynamic collapse from GI cause present")

    if clinical_features.get("peritoneal_signs"):
        findings.append("Peritoneal signs present - concern for perforation")

    # Apply grading hierarchy (worst feature determines grade)
    # Grade 4: Life-threatening (perforation, ischemic bowel, necrosis)
    if clinical_features.get("peritoneal_signs"):
        grade = 4
        description = "Life-threatening consequences (perforation/ischemia/necrosis); urgent intervention indicated"
        management = ("Hold ICPI permanently; IV methylprednisolone 2 mg/kg/day; "
                     "surgical consult; infliximab contraindicated if perforation; consider vedolizumab")
        return {"grade": grade, "grade_description": description, "management": management, "findings": findings}

    # Grade 3: >=7 stools above baseline, incontinence, hemodynamic collapse, limiting self-care ADL
    if (stools_above_baseline >= 7 or
        clinical_features.get("incontinence") or
        clinical_features.get("hemodynamic_collapse_gi") or
        clinical_features.get("limiting_self_care_adl")):
        grade = 3
        description = (">=7 stools/day above baseline; incontinence; hemodynamic compromise; "
                      "hospitalization indicated; limiting self-care ADL")
        management = ("Hold ICPI; start IV methylprednisolone 1-2 mg/kg/day; "
                     "GI consult and endoscopy; if no improvement in 48-72h, "
                     "consider infliximab (if no perforation/sepsis) or vedolizumab; "
                     "permanent ICPI discontinuation if recurrent")
        return {"grade": grade, "grade_description": description, "management": management, "findings": findings}

    # Grade 2: 4-6 stools above baseline, abdominal pain, blood in stool without hemodynamic changes
    if (4 <= stools_above_baseline <= 6 or
        clinical_features.get("abdominal_pain") or
        (clinical_features.get("blood_in_stool") and not clinical_features.get("hemodynamic_collapse_gi")) or
        clinical_features.get("limiting_instrumental_adl")):
        grade = 2
        description = ("4-6 stools/day above baseline; abdominal pain; blood in stool "
                      "without hemodynamic changes; limiting instrumental ADL")
        management = ("Hold ICPI; start prednisone 1-2 mg/kg/day; consider GI consult "
                     "and endoscopy; resume ICPI when symptoms resolve to <=Grade 1")
        return {"grade": grade, "grade_description": description, "management": management, "findings": findings}

    # Grade 1: <4 stools above baseline, asymptomatic
    grade = 1
    description = "<4 stools/day above baseline; asymptomatic or mild symptoms"
    management = ("Continue ICPI with close monitoring; symptomatic treatment (loperamide); "
                 "consider stool studies to rule out infectious causes")
    return {"grade": grade, "grade_description": description, "management": management, "findings": findings}


async def main(patient_id: str):
    """Main function to grade immune-related colitis for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch all clinical data
        data = await fetch_all_clinical_data(patient_id, manager)

        # Step 2: Extract stool frequency
        current_freq, baseline_freq = extract_stool_frequency(data)
        stools_above_baseline = current_freq - baseline_freq

        # Step 3: Assess clinical features
        clinical_features = assess_clinical_features(data)

        # Step 4: Grade the colitis
        result = grade_colitis(stools_above_baseline, clinical_features)

        # Output results
        print("=" * 60)
        print("Immune-Related Colitis Grading (CTCAE v5.0 / ASCO)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Stool Frequency Assessment:")
        print(f"  Current frequency: {current_freq:.0f} stools/day")
        print(f"  Baseline frequency: {baseline_freq:.0f} stools/day")
        print(f"  Increase above baseline: {stools_above_baseline:.0f} stools/day")
        print()
        print("Clinical Features:")
        any_feature = False
        for key, value in clinical_features.items():
            if value:
                print(f"  - {key.replace('_', ' ').title()}: PRESENT")
                any_feature = True
        if not any_feature:
            print("  - No concerning clinical features (no blood, no severe pain, no incontinence)")
        print()
        print(f"Grade: {result['grade']}")
        print(f"Description: {result['grade_description']}")
        print(f"Management: {result['management']}")
        print()
        print("Key Findings:")
        for finding in result["findings"]:
            print(f"  - {finding}")

        # Show related diagnoses
        colitis_dx = [r.get("diagnosis_name", "") for r in data["diagnostics"]
                      if any(kw in (r.get("diagnosis_name", "") or "").lower()
                             for kw in ["colitis", "diarrhea", "bowel", "gi", "gastro"])]
        if colitis_dx:
            print()
            print("Related Diagnoses:")
            for dx in colitis_dx:
                print(f"  - {dx}")

        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Grade immune-related colitis")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
