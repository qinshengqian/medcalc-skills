#!/usr/bin/env python3
"""
ABC/2 Formula for Intracerebral Hemorrhage Volume Calculator

Estimates ICH volume using the ABC/2 method (Kothari formula) based on
CT head imaging findings retrieved from the EHR.

Volume (mL) = (A × B × C) / 2
where:
  A = maximum length (longest diameter) of hematoma in cm
  B = maximum width perpendicular to A on the same slice in cm
  C = number of slices with hematoma × slice thickness in cm
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def get_ct_findings(manager, patient_id: str) -> list:
    """Query the EHR for non-contrast CT head findings for the given patient."""
    query = f"""
    SELECT 
        exam_type,
        exam_item_name,
        exam_method,
        exam_findings,
        exam_conclusion,
        intact_exam_report,
        exam_time
    FROM examination_report 
    WHERE patient_id = '{patient_id}' 
      AND (
        exam_type ILIKE '%CT%' 
        OR exam_item_name ILIKE '%CT%' 
        OR exam_item_name ILIKE '%head%'
        OR exam_item_name ILIKE '%brain%'
        OR exam_item_name ILIKE '%cranial%'
      )
      AND (exam_method ILIKE '%non-contrast%' OR exam_method ILIKE '%non contrast%' OR exam_item_name ILIKE '%without contrast%')
    ORDER BY exam_time DESC
    """
    
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    
    # Handle nested MCP SQL result format: [{"sql_id": 0, "result": [<rows>]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            rows = first_item["result"]
        else:
            rows = parsed
    else:
        rows = parsed if isinstance(parsed, list) else []
    
    return rows


def check_hemorrhage_present(findings_text: str) -> bool:
    """Check if the radiology findings indicate intracerebral hemorrhage."""
    if not findings_text:
        return False
    text_lower = findings_text.lower()
    
    # Negative indicators (no hemorrhage) - check first
    no_hemorrhage_terms = [
        'no acute intracranial hemorrhage',
        'no intracranial hemorrhage',
        'no intracerebral hemorrhage',
        'no hemorrhage',
        'no haemorrhage',
        'no acute hemorrhage',
        'without hemorrhage',
        'no evidence of hemorrhage',
        'no evidence of haemorrhage',
        'no bleed',
        'negative for hemorrhage',
    ]
    
    for term in no_hemorrhage_terms:
        if term in text_lower:
            return False
    
    # Positive indicators for hemorrhage
    hemorrhage_terms = [
        'intracerebral hemorrhage',
        'intracranial hemorrhage',
        'intraparenchymal hemorrhage',
        'intraparenchymal haemorrhage',
        'intracerebral haemorrhage',
        'intracranial haemorrhage',
        'hematoma',
        'haematoma',
        'hemorrhage',
        'haemorrhage',
        'bleeding',
        'hyperdense lesion',
    ]
    
    for term in hemorrhage_terms:
        if term in text_lower:
            return True
    
    return False


def extract_measurements(findings_text: str) -> dict:
    """
    Extract A, B, C measurements from radiology findings.
    
    Looks for common patterns in radiology reports that describe hematoma dimensions.
    """
    measurements = {"A": None, "B": None, "C": None, "slice_thickness_cm": 0.5}
    
    if not findings_text:
        return measurements
    
    # Try to find explicit dimension measurements
    # Patterns like "X cm x Y cm", "X × Y cm", "measuring X x Y x Z cm"
    # Look for 3D measurements first (A x B x C)
    pattern_3d = re.findall(
        r'(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)',
        findings_text, re.IGNORECASE
    )
    
    if pattern_3d:
        dims = pattern_3d[0]
        measurements['A'] = float(dims[0])
        measurements['B'] = float(dims[1])
        measurements['C'] = float(dims[2])
        return measurements
    
    # Look for 2D measurements (A x B) with separate depth mention
    pattern_2d = re.findall(
        r'(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)',
        findings_text, re.IGNORECASE
    )
    
    if pattern_2d:
        dims = pattern_2d[0]
        measurements['A'] = float(dims[0])
        measurements['B'] = float(dims[1])
    
    # Look for slice thickness
    thickness_match = re.findall(
        r'(\d+\.?\d*)\s*(?:mm)\s*(?:slice|thickness|section)',
        findings_text, re.IGNORECASE
    )
    if thickness_match:
        measurements['slice_thickness_cm'] = float(thickness_match[0]) / 10.0
    
    # Look for number of slices mention
    slices_match = re.findall(
        r'(\d+)\s*(?:consecutive\s*)?(?:slices?|cuts?|images?)\s*(?:with|showing|demonstrating)?',
        findings_text, re.IGNORECASE
    )
    if slices_match:
        num_slices = int(slices_match[0])
        if measurements['C'] is None:
            measurements['C'] = num_slices * measurements['slice_thickness_cm']
    
    # Look for depth/height measurement
    depth_match = re.findall(
        r'(?:depth|height|craniocaudal)\s*(?:measuring\s*)?(?:of\s*)?(\d+\.?\d*)\s*(?:cm|mm)',
        findings_text, re.IGNORECASE
    )
    if depth_match:
        measurements['C'] = float(depth_match[0])
    
    return measurements


def calculate_abc2(a: float, b: float, c: float) -> float:
    """Calculate ICH volume using ABC/2 formula."""
    return (a * b * c) / 2.0


def categorize_volume(volume: float) -> str:
    """Categorize ICH volume into clinical categories."""
    if volume < 30:
        return "Small (<30 mL)"
    elif volume <= 60:
        return "Moderate (30-60 mL)"
    else:
        return "Large (>60 mL)"


async def main():
    parser = argparse.ArgumentParser(description="ABC/2 Formula for ICH Volume Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    
    patient_id = args.patient_id
    
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Step 1: Get CT findings from EHR
        ct_results = await get_ct_findings(manager, patient_id)
        
        if not ct_results:
            result = {
                "patient_id": patient_id,
                "hemorrhage_present": False,
                "A": None,
                "B": None,
                "C": None,
                "volume_ml": None,
                "volume_category": None,
                "message": "No non-contrast CT head examination found for this patient."
            }
            print(json.dumps(result, indent=2))
            return
        
        # Step 2: Check for hemorrhage in CT findings
        ct_exam = ct_results[0]  # Most recent CT
        combined_text = " ".join(filter(None, [
            ct_exam.get("exam_findings", ""),
            ct_exam.get("exam_conclusion", ""),
            ct_exam.get("intact_exam_report", "")
        ]))
        
        hemorrhage_present = check_hemorrhage_present(combined_text)
        
        if not hemorrhage_present:
            result = {
                "patient_id": patient_id,
                "hemorrhage_present": False,
                "A": None,
                "B": None,
                "C": None,
                "volume_ml": None,
                "volume_category": None,
                "ct_findings": ct_exam.get("exam_findings", ""),
                "ct_conclusion": ct_exam.get("exam_conclusion", ""),
                "message": "No intracerebral hemorrhage identified on non-contrast CT. ABC/2 formula is not applicable. Findings are consistent with ischemic stroke rather than hemorrhagic stroke."
            }
            print(json.dumps(result, indent=2))
            return
        
        # Step 3: Extract measurements if hemorrhage is present
        measurements = extract_measurements(combined_text)
        
        a = measurements.get("A")
        b = measurements.get("B")
        c = measurements.get("C")
        
        if a is not None and b is not None and c is not None:
            # Step 4: Calculate volume
            volume = calculate_abc2(a, b, c)
            category = categorize_volume(volume)
            
            result = {
                "patient_id": patient_id,
                "hemorrhage_present": True,
                "A_cm": a,
                "B_cm": b,
                "C_cm": c,
                "volume_ml": round(volume, 1),
                "volume_category": category,
                "ct_findings": ct_exam.get("exam_findings", ""),
                "ct_conclusion": ct_exam.get("exam_conclusion", ""),
                "message": f"ICH volume estimated at {volume:.1f} mL ({category})."
            }
        else:
            result = {
                "patient_id": patient_id,
                "hemorrhage_present": True,
                "A_cm": a,
                "B_cm": b,
                "C_cm": c,
                "volume_ml": None,
                "volume_category": None,
                "ct_findings": ct_exam.get("exam_findings", ""),
                "ct_conclusion": ct_exam.get("exam_conclusion", ""),
                "message": "Intracerebral hemorrhage is identified but explicit A, B, C measurements are not available in the radiology report. Manual measurement on CT images is required for ABC/2 calculation."
            }
        
        print(json.dumps(result, indent=2))
        
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
