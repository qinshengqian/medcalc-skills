#!/usr/bin/env python3
"""
NPUAP Pressure Injury Staging System Calculator

Classifies pressure injuries into stages based on clinical findings
documented in the EHR, following the 2016 NPUAP staging guidelines.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP, unwrapping the {sql_id, result} envelope."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result

    # Handle the [{"sql_id": 0, "result": [...]}] envelope
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return data if isinstance(data, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve clinical data from EHR for NPUAP staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for skin findings
    sql_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination,
                   admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 5
            """
        }
    )
    admission_rows = parse_sql_result(sql_result)

    # Query diagnostic records for pressure injury diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (diagnosis_name ILIKE '%pressure%' OR diagnosis_name ILIKE '%ulcer%'
                 OR diagnosis_name ILIKE '%injury%' OR diagnosis_name ILIKE '%skin%')
            LIMIT 10
            """
        }
    )
    diag_rows = parse_sql_result(diag_result)

    # Query examination reports for wound/skin assessments
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (exam_findings ILIKE '%skin%' OR exam_findings ILIKE '%sacral%'
                 OR exam_findings ILIKE '%pressure%' OR exam_findings ILIKE '%erythema%'
                 OR exam_findings ILIKE '%wound%'
                 OR exam_conclusion ILIKE '%pressure%' OR exam_conclusion ILIKE '%skin%'
                 OR exam_conclusion ILIKE '%erythema%')
            LIMIT 10
            """
        }
    )
    exam_rows = parse_sql_result(exam_result)

    await manager.cleanup()

    return {
        "admission": admission_rows,
        "diagnoses": diag_rows,
        "examinations": exam_rows
    }


def extract_clinical_features(data: dict) -> dict:
    """Extract NPUAP-relevant clinical features from EHR data."""
    texts = []

    # Collect text from admission records
    for row in data.get("admission", []):
        for key in ["physical_examination", "intact_physical_examination",
                     "admission_diagnosis", "initial_diagnosis"]:
            val = row.get(key)
            if val:
                texts.append(str(val))

    # Collect text from diagnostic records
    for row in data.get("diagnoses", []):
        val = row.get("diagnosis_name")
        if val:
            texts.append(str(val))

    # Collect text from examination reports
    for row in data.get("examinations", []):
        for key in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = row.get(key)
            if val:
                texts.append(str(val))

    combined = " ".join(texts).lower()

    features = {}

    # ---- Skin intact ----
    features["skin_intact"] = bool(
        re.search(r'intact skin', combined)
        or (re.search(r'\bintact\b', combined)
            and not re.search(r'\bulcer|wound|breakdown|open|skin loss|epidermal loss', combined))
    )

    # ---- Non-blanchable erythema ----
    features["non_blanchable_erythema"] = bool(
        re.search(r'non.?blanchable erythema|non.?blanchable redness|non.?blanching erythema|'
                  r'erythema.*not blanch|persistent.*erythema|non.?blanchable', combined)
    )

    # ---- Blistering ----
    if re.search(r'no blister|without blister|absence of blister', combined):
        features["blistering"] = False
    else:
        features["blistering"] = bool(re.search(r'blister', combined))

    # ---- Partial thickness loss ----
    if re.search(r'no epidermal loss|no partial', combined):
        features["partial_thickness_loss"] = False
    else:
        features["partial_thickness_loss"] = bool(
            re.search(r'partial.?thickness|shallow ulcer|dermis exposed|epidermal loss', combined)
        )

    # ---- Full thickness loss ----
    features["full_thickness_loss"] = bool(
        re.search(r'full.?thickness|subcutaneous fat visible|subcutaneous fat exposed', combined)
        and not re.search(r'exposed fascia|exposed muscle|exposed bone|exposed tendon', combined)
    )

    # ---- Fascia/muscle/bone exposed ----
    features["fascia_muscle_bone_exposed"] = bool(
        re.search(r'exposed fascia|exposed muscle|exposed bone|exposed tendon|'
                  r'exposed ligament|exposed cartilage|fascia.*visible|muscle.*visible|bone.*visible', combined)
    )

    # ---- Slough or eschar obscuring ----
    if re.search(r'no slough|without slough|absence of slough', combined):
        features["slough_or_eschar_obscuring"] = False
    else:
        features["slough_or_eschar_obscuring"] = bool(
            re.search(r'slough|eschar', combined)
            and re.search(r'obscuring|obscured|cannot determine', combined)
        )

    # ---- Deep tissue injury presentation ----
    features["deep_tissue_injury_presentation"] = bool(
        re.search(r'purple|maroon|blood.?filled blister|deep tissue pressure', combined)
        and not re.search(r'no purple|no maroon', combined)
    )

    # ---- Warmth ----
    if re.search(r'no warmth|not warm|normothermic', combined):
        features["warmth"] = False
    else:
        features["warmth"] = bool(re.search(r'\bwarm\b', combined))

    # ---- Tenderness ----
    if re.search(r'no tender|non.?tender|not tender', combined):
        features["tenderness"] = False
    else:
        features["tenderness"] = bool(re.search(r'\btender|tenderness|painful', combined))

    # ---- Edema ----
    if re.search(r'no edema|no swelling|no oedema', combined):
        features["edema"] = False
    else:
        features["edema"] = bool(re.search(r'\bedema|swelling|oedema', combined))

    # ---- Consistency change ----
    features["consistency_change"] = bool(
        re.search(r'\bfirmer|bogier|boggy|indurat', combined)
    )

    # ---- Location ----
    location = None
    for loc in ["sacral", "sacrum", "heel", "coccyx", "ischial", "trochanter",
                "malleolus", "occiput", "ear"]:
        if re.search(loc, combined):
            location = loc.capitalize()
            break
    features["location"] = location

    features["_combined_text"] = combined
    return features


def stage_pressure_injury(features: dict) -> dict:
    """
    Apply the NPUAP staging decision tree.

    Hierarchy:
    1. Deep Tissue Pressure Injury (DTPI)
    2. Unstageable
    3. Stage 4
    4. Stage 3
    5. Stage 2
    6. Stage 1
    """

    # Step 1: Deep Tissue Pressure Injury
    if features.get("deep_tissue_injury_presentation"):
        return {
            "stage": "Deep Tissue Pressure Injury (DTPI)",
            "stage_number": "DTPI",
            "description": (
                "Purple or maroon localized area of discolored intact skin or "
                "blood-filled blister due to damage of underlying soft tissue "
                "from pressure or shear. The area may be preceded by painful, "
                "firm, mushy, boggy, or warmer/cooler tissue."
            ),
            "clinical_significance": (
                "Monitor closely; may evolve rapidly to reveal actual depth of tissue damage. "
                "Protect area from additional pressure/shear. Implement intensive prevention "
                "bundle with specialized support surface and frequent repositioning. "
                "Avoid direct pressure on the affected area."
            )
        }

    # Step 2: Unstageable
    if features.get("slough_or_eschar_obscuring"):
        return {
            "stage": "Unstageable Pressure Injury",
            "stage_number": "Unstageable",
            "description": (
                "Full-thickness skin and tissue loss in which the extent of tissue "
                "damage within the ulcer cannot be confirmed because it is obscured "
                "by slough or eschar. If slough or eschar is removed, a Stage 3 or "
                "Stage 4 injury will be revealed."
            ),
            "clinical_significance": (
                "Do not stage until wound bed is visible. Debridement may be needed "
                "to determine true depth. Stable, dry eschar on the heel may not "
                "require debridement. Implement pressure redistribution and wound care "
                "appropriate for full-thickness injury once staged."
            )
        }

    # Step 3: Stage 4
    if features.get("fascia_muscle_bone_exposed"):
        return {
            "stage": "Stage 4 Pressure Injury",
            "stage_number": 4,
            "description": (
                "Full-thickness skin and tissue loss with exposed fascia, muscle, "
                "tendon, ligament, cartilage, or bone in the ulcer. Slough or "
                "eschar may be visible. Epibole (rolled edges), undermining, and/or "
                "tunneling often occur."
            ),
            "clinical_significance": (
                "Requires aggressive wound care and possible surgical intervention. "
                "Infection prevention is critical. Osteomyelitis must be ruled out. "
                "Use specialized support surface (Group 2/3). Implement intensive "
                "prevention bundle. Nutritional optimization essential. "
                "Reposition every 2 hours minimum; avoid positioning on injury."
            )
        }

    # Step 4: Stage 3
    if features.get("full_thickness_loss"):
        return {
            "stage": "Stage 3 Pressure Injury",
            "stage_number": 3,
            "description": (
                "Full-thickness skin loss with visible subcutaneous fat but no "
                "exposed fascia, muscle, tendon, ligament, cartilage, or bone. "
                "Granulation tissue, epibole (rolled edges), undermining, and/or "
                "tunneling may be present. Slough may be present but does not "
                "obscure the depth of tissue loss."
            ),
            "clinical_significance": (
                "Wound care with moisture-retentive dressings; debridement if needed. "
                "Pressure redistribution surface required. Nutritional support "
                "critical (protein, calories, hydration). Reposition every 2 hours. "
                "Monitor for signs of infection. Consider negative pressure wound "
                "therapy for complex wounds."
            )
        }

    # Step 5: Stage 2
    if features.get("partial_thickness_loss") or features.get("blistering"):
        return {
            "stage": "Stage 2 Pressure Injury",
            "stage_number": 2,
            "description": (
                "Partial-thickness skin loss with exposed dermis. The wound bed "
                "is viable, pink or red, and moist, and may also present as an "
                "intact or ruptured serum-filled blister. Adipose (fat) is not "
                "visible and deeper tissues are not visible. Granulation tissue, "
                "slough, and eschar are not present."
            ),
            "clinical_significance": (
                "Moisture-retentive dressing (e.g., thin hydrocolloid, foam, or "
                "transparent film). Protect from further friction/shear injury. "
                "Pressure relief essential. Address moisture management. "
                "Reposition every 2 hours. Monitor for signs of infection. "
                "Most Stage 2 injuries heal within 1-2 weeks with proper care."
            )
        }

    # Step 6: Stage 1
    if features.get("skin_intact") and features.get("non_blanchable_erythema"):
        additional_findings = []
        if features.get("warmth"):
            additional_findings.append("warmth to touch")
        if features.get("tenderness"):
            additional_findings.append("tenderness")
        if features.get("edema"):
            additional_findings.append("edema")
        if features.get("consistency_change"):
            additional_findings.append("consistency change (firmer/bogier)")

        additional_text = ""
        if additional_findings:
            additional_text = f" Additional findings: {', '.join(additional_findings)}."

        return {
            "stage": "Stage 1 Pressure Injury",
            "stage_number": 1,
            "description": (
                "Intact skin with non-blanchable erythema of a localized area "
                "usually over a bony prominence. The area may be painful, firm, "
                "soft, warmer, or cooler compared to adjacent tissue. Darkly "
                "pigmented skin may not have visible blanching; its color may "
                "differ from the surrounding area." + additional_text
            ),
            "clinical_significance": (
                "This is the earliest detectable sign of pressure injury and indicates "
                "a critical window for intervention. Immediate implementation of "
                "pressure redistribution strategies is essential: specialized "
                "support surface (foam or alternating pressure mattress), "
                "repositioning every 2 hours, heel suspension, and minimize "
                "head-of-bed elevation. Protect the area from friction and shear. "
                "Manage moisture (incontinence-associated dermatitis must be "
                "differentiated and treated separately). Apply transparent film "
                "or thin hydrocolloid for protection. Nutritional optimization "
                "is important. Monitor frequently (at least every shift) for "
                "progression. Given the non-blanchable nature of the erythema, "
                "tissue injury has already occurred — this is not merely a "
                "warning sign but an established injury requiring active "
                "prevention of progression."
            )
        }

    # No pressure injury staged
    return {
        "stage": "No Pressure Injury Classified",
        "stage_number": 0,
        "description": (
            "Insufficient clinical features to classify a pressure injury stage. "
            "Skin may be intact without non-blanchable erythema, or clinical "
            "documentation is insufficient for staging."
        ),
        "clinical_significance": (
            "Complete a comprehensive skin assessment including blanching test. "
            "Document presence/absence of non-blanchable erythema, tissue loss, "
            "and exposed structures. Continue routine prevention measures."
        )
    }


async def main_async(patient_id: str):
    """Main async function to calculate NPUAP stage."""
    print("=" * 60)
    print("NPUAP Pressure Injury Staging System")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Step 1: Retrieve patient data
    print("\n[Step 1] Retrieving patient data from EHR...")
    data = await get_patient_data(patient_id)

    # Step 2: Extract clinical features
    print("[Step 2] Extracting clinical features from documentation...")
    features = extract_clinical_features(data)

    print("\nExtracted Clinical Features:")
    print("-" * 40)
    for key, value in features.items():
        if key != "_combined_text":
            print(f"  {key}: {value}")

    # Step 3: Apply NPUAP staging
    print("\n[Step 3] Applying NPUAP staging decision tree...")
    result = stage_pressure_injury(features)

    # Step 4: Output
    print("\n" + "=" * 60)
    print("NPUAP STAGING RESULT")
    print("=" * 60)
    print(f"\n  Stage: {result['stage']}")
    if result.get('stage_number'):
        print(f"  Stage Number: {result['stage_number']}")
    print(f"\n  Description: {result['description']}")
    print(f"\n  Clinical Significance: {result['clinical_significance']}")
    if features.get("location"):
        print(f"\n  Location: {features['location']}")
    print("\n" + "=" * 60)

    # Return structured output
    output = {
        "patient_id": patient_id,
        "clinical_features": {k: v for k, v in features.items() if k != "_combined_text"},
        "npuap_staging": result
    }
    print("\nStructured Output:")
    print(json.dumps(output, indent=2, ensure_ascii=False))

    return output


def main():
    parser = argparse.ArgumentParser(description="NPUAP Pressure Injury Staging System")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
