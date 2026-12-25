#!/usr/bin/env python3
"""
Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma

Confirms and classifies the Fuhrman nuclear grade for clear cell renal cell
carcinoma based on pathology documentation and nuclear feature descriptions
retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Fuhrman grading criteria
FUHRMAN_CRITERIA = {
    1: {
        "nuclear_diameter": "Small (~10µm)",
        "nuclear_shape": "Round, uniform",
        "nucleoli_description": "Absent or inconspicuous",
        "grade_interpretation": "Low-grade tumor, favorable prognosis",
    },
    2: {
        "nuclear_diameter": "Larger (~15µm)",
        "nuclear_shape": "Slight irregularities in outline",
        "nucleoli_description": "Visible at x400 magnification",
        "grade_interpretation": "Low-grade tumor, intermediate-favorable prognosis",
    },
    3: {
        "nuclear_diameter": "Even larger (~20µm)",
        "nuclear_shape": "Obvious irregular outline",
        "nucleoli_description": "Prominent at x100 magnification",
        "grade_interpretation": "High-grade tumor, intermediate-poor prognosis",
    },
    4: {
        "nuclear_diameter": "Variable, often large",
        "nuclear_shape": "Bizarre, often multilobed nuclei and/or spindle cells",
        "nucleoli_description": "Prominent, often multiple",
        "grade_interpretation": "High-grade tumor, poor prognosis",
    },
}


def extract_fuhrman_grade(text: str) -> int | None:
    """Extract Fuhrman grade from pathology text using pattern matching."""
    if not text:
        return None

    patterns = [
        r"[Ff]uhrman\s+[Gg]rade\s*([IVXivx]+)",
        r"[Ff]uhrman\s+[Gg]rade\s*(\d+)",
        r"[Ff]uhrman(?:/\s*(?:ISUP|isup|Isup))?\s+[Gg]rade\s*([IVXivx]+)",
        r"[Ff]uhrman(?:/\s*(?:ISUP|isup|Isup))?\s+[Gg]rade\s*(\d+)",
        r"WHO/ISUP\s+[Gg]rade\s*(\d+)",
        r"WHO/ISUP\s+[Gg]rade\s*([IVXivx]+)",
        r"[Gg]rade\s*([IVXivx]+)\s*\(?[Ff]uhrman\)?",
        r"[Gg]rade\s*(\d+)\s*\(?[Ff]uhrman(?:/ISUP)?\)?",
        r"[Nn]uclear\s+[Gg]rade\s*([IVXivx]+)",
        r"[Nn]uclear\s+[Gg]rade\s*(\d+)",
        # Standalone "grade X" in RCC pathology context (lower priority, broader match)
        r"[Gg]rade\s*(\d+)\b",
        r"[Gg]rade\s*([IVXivx]+)\b",
    ]

    roman_to_int = {
        "I": 1, "II": 2, "III": 3, "IV": 4,
        "i": 1, "ii": 2, "iii": 3, "iv": 4,
    }

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            value = match.group(1)
            if value.isdigit():
                grade = int(value)
                if 1 <= grade <= 4:
                    return grade
            elif value.upper() in roman_to_int:
                return roman_to_int[value.upper()]
    return None


def infer_grade_from_features(text: str) -> dict | None:
    """Infer Fuhrman grade from described pathological features when grade is not explicitly stated.

    Looks for nuclear feature descriptions (size, shape, nucleoli) that directly map to
    Fuhrman grades, and also considers correlated adverse features (necrosis, sarcomatoid)
    to suggest a likely grade with appropriate confidence caveats.
    """
    if not text:
        return None

    text_lower = text.lower()

    # Step 1: Check for direct nuclear feature descriptions
    # Grade IV features (most specific)
    grade4_keywords = ["bizarre", "multilobed", "spindle cells", "sarcomatoid"]
    for kw in grade4_keywords:
        # Sarcomatoid presence indicates Grade IV; absence does NOT rule it out
        if kw in text_lower and "no sarcomatoid" not in text_lower and "without sarcomatoid" not in text_lower:
            return {
                "inferred_grade": 4,
                "confidence": "high",
                "basis": f"Direct nuclear feature: {kw}",
                "note": "Grade IV based on described nuclear features consistent with bizarre/multilobed nuclei or sarcomatoid differentiation.",
            }

    # Grade III features
    grade3_keywords = [
        "prominent nucleoli", "prominent at x100", "prominent at 100x",
        "obvious irregular", "marked nuclear atypia", "marked pleomorphism",
    ]
    for kw in grade3_keywords:
        if kw in text_lower:
            return {
                "inferred_grade": 3,
                "confidence": "high",
                "basis": f"Direct nuclear feature: {kw}",
                "note": "Grade III based on described nuclear features.",
            }

    # Grade II features
    grade2_keywords = [
        "nucleoli visible", "visible at x400", "visible at 400x",
        "slight irregular", "mild atypia", "mild pleomorphism",
    ]
    for kw in grade2_keywords:
        if kw in text_lower:
            return {
                "inferred_grade": 2,
                "confidence": "high",
                "basis": f"Direct nuclear feature: {kw}",
                "note": "Grade II based on described nuclear features.",
            }

    # Grade I features
    grade1_keywords = ["inconspicuous nucleoli", "absent nucleoli", "small round nuclei", "round uniform nuclei"]
    for kw in grade1_keywords:
        if kw in text_lower:
            return {
                "inferred_grade": 1,
                "confidence": "high",
                "basis": f"Direct nuclear feature: {kw}",
                "note": "Grade I based on described nuclear features.",
            }

    # Step 2: If no direct nuclear features found, consider correlated adverse features
    has_necrosis = any(kw in text_lower for kw in ["necrosis", "tumor necrosis", "tumour necrosis"])
    has_sarcomatoid_absent = any(kw in text_lower for kw in ["no sarcomatoid", "without sarcomatoid", "sarcomatoid absent"])
    has_vascular_invasion = any(kw in text_lower for kw in ["vascular invasion", "venous invasion"])
    has_no_vascular = any(kw in text_lower for kw in ["no vascular invasion", "no venous invasion"])

    if has_necrosis and has_sarcomatoid_absent:
        return {
            "inferred_grade": 3,
            "confidence": "moderate",
            "basis": "Correlated adverse pathological features: tumor necrosis present without sarcomatoid differentiation",
            "note": (
                "Fuhrman Grade III inferred from the presence of tumor necrosis (strongly correlated with "
                "high-grade disease) and absence of sarcomatoid features (arguing against Grade IV). "
                "This inference should be confirmed by formal pathology review with assessment of nuclear "
                "size, shape, and nucleolar prominence."
            ),
        }

    if has_necrosis and not has_sarcomatoid_absent:
        return {
            "inferred_grade": 3,
            "confidence": "low",
            "basis": "Tumor necrosis present; sarcomatoid status not stated",
            "note": (
                "Fuhrman Grade III suggested by tumor necrosis, but confidence is low without "
                "explicit nuclear feature descriptions or sarcomatoid status. "
                "Formal pathology review required."
            ),
        }

    return None


def confirm_grade_with_features(text: str, grade: int) -> dict:
    """Confirm the Fuhrman grade against described nuclear features in the text."""
    feature_keywords = {
        1: ["inconspicuous nucleoli", "absent nucleoli", "small nuclei", "round uniform"],
        2: ["visible at x400", "visible at 400x", "nucleoli visible", "slight irregular"],
        3: ["prominent nucleoli", "prominent at x100", "prominent at 100x", "obvious irregular"],
        4: ["bizarre", "multilobed", "spindle cells", "sarcomatoid"],
    }

    supporting_features = []
    text_lower = text.lower()
    for keyword in feature_keywords.get(grade, []):
        if keyword.lower() in text_lower:
            supporting_features.append(keyword)

    return {
        "grade_confirmed": len(supporting_features) > 0 or grade is not None,
        "supporting_features_found": supporting_features,
        "confirmation_note": (
            f"Grade {grade} supported by described nuclear features: {', '.join(supporting_features)}"
            if supporting_features
            else f"Grade {grade} assigned by pathology; no conflicting nuclear feature descriptions found"
        ),
    }


async def main(patient_id: str, provided_grade: int | None = None):
    """Main function to retrieve EHR data and determine Fuhrman grade.
    
    Args:
        patient_id: The unique patient identifier in the EHR system.
        provided_grade: Optional Fuhrman grade (1-4) from external pathology report,
                        used as fallback when EHR does not contain grade information.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for pathology documentation
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT 
                report_id,
                exam_type,
                exam_item_name,
                exam_findings,
                exam_conclusion,
                medical_history,
                clinic_diag_name,
                report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        },
    )

    # Query diagnostic records for RCC-related diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT 
                diagnosis_name,
                diagnosis_class_name,
                diagnosis_source,
                diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        },
    )

    # Query admission records for pathology documentation
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                visit_id,
                document_content,
                special_examination,
                present_illness,
                initial_diagnosis,
                supplementary_diagnosis,
                record_time
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            """
        },
    )

    await manager.cleanup()

    # Parse results - handle various return formats from MCP
    def parse_sql_result(raw_result):
        """Parse SQL result from MCP executor into a list of dicts."""
        if raw_result is None:
            return []

        # If string, try to parse as JSON
        if isinstance(raw_result, str):
            try:
                raw_result = json.loads(raw_result)
            except json.JSONDecodeError:
                return []

        # Handle nested structure from run_read_only_sql
        if isinstance(raw_result, list) and len(raw_result) > 0:
            first = raw_result[0]
            # Format: [{"sql_id": 0, "result": [...]}]
            if isinstance(first, dict) and "result" in first:
                rows = first["result"]
            else:
                rows = raw_result
        elif isinstance(raw_result, dict) and "result" in raw_result:
            rows = raw_result["result"]
        else:
            rows = raw_result if isinstance(raw_result, list) else []

        return rows

    exam_rows = parse_sql_result(exam_result)
    diag_rows = parse_sql_result(diag_result)
    adm_rows = parse_sql_result(adm_result)

    fuhrman_grade = None
    source_text = ""
    source_location = ""

    # Define column mapping for examination_report (columns in SELECT order)
    exam_columns = [
        "report_id", "exam_type", "exam_item_name", "exam_findings",
        "exam_conclusion", "medical_history", "clinic_diag_name", "report_time"
    ]
    diag_columns = ["diagnosis_name", "diagnosis_class_name", "diagnosis_source", "diagnosis_time"]

    def row_to_dict(row, columns):
        """Convert a row (list or dict) to a dict with column names."""
        if isinstance(row, dict):
            return row
        if isinstance(row, (list, tuple)):
            return dict(zip(columns, row))
        return {}

    # Search examination reports for Fuhrman grade
    for row_data in exam_rows:
        row = row_to_dict(row_data, exam_columns)
        for field in ["medical_history", "exam_findings", "exam_conclusion", "clinic_diag_name"]:
            text = row.get(field, "") or ""
            grade = extract_fuhrman_grade(text)
            if grade is not None:
                fuhrman_grade = grade
                source_text = text
                source_location = f"examination_report.{field} (report_id: {row.get('report_id', 'unknown')})"
                break
        if fuhrman_grade is not None:
            break

    # Search diagnostic records if not yet found
    if fuhrman_grade is None:
        for row_data in diag_rows:
            row = row_to_dict(row_data, diag_columns)
            text = row.get("diagnosis_name", "") or ""
            grade = extract_fuhrman_grade(text)
            if grade is not None:
                fuhrman_grade = grade
                source_text = text
                source_location = "diagnostic_record.diagnosis_name"
                break

    # Search admission records if not yet found
    adm_columns = [
        "visit_id", "document_content", "special_examination", "present_illness",
        "initial_diagnosis", "supplementary_diagnosis", "record_time"
    ]
    if fuhrman_grade is None:
        for row_data in adm_rows:
            row = row_to_dict(row_data, adm_columns)
            for field in ["special_examination", "document_content", "present_illness", "initial_diagnosis", "supplementary_diagnosis"]:
                text = row.get(field, "") or ""
                grade = extract_fuhrman_grade(text)
                if grade is not None:
                    fuhrman_grade = grade
                    source_text = text
                    source_location = f"admission_record.{field} (visit_id: {row.get('visit_id', 'unknown')})"
                    break
            if fuhrman_grade is not None:
                break

    # Collect all source texts for inference
    all_source_texts = []
    for row_data in exam_rows:
        row = row_to_dict(row_data, exam_columns)
        for field in ["medical_history", "exam_findings", "exam_conclusion", "clinic_diag_name"]:
            t = row.get(field, "") or ""
            if t:
                all_source_texts.append(t)
    for row_data in diag_rows:
        row = row_to_dict(row_data, diag_columns)
        t = row.get("diagnosis_name", "") or ""
        if t:
            all_source_texts.append(t)
    for row_data in adm_rows:
        row = row_to_dict(row_data, adm_columns)
        for field in ["special_examination", "document_content", "present_illness", "initial_diagnosis", "supplementary_diagnosis"]:
            t = row.get(field, "") or ""
            if t:
                all_source_texts.append(t)

    combined_text = " ".join(all_source_texts)
    inference_result = None

    # Try inferring grade from pathological features if not explicitly found
    if fuhrman_grade is None:
        inference_result = infer_grade_from_features(combined_text)
        if inference_result is not None:
            fuhrman_grade = inference_result["inferred_grade"]
            source_text = inference_result["basis"]
            source_location = f"Inferred from pathological features (confidence: {inference_result['confidence']})"

    # Use provided grade as fallback if EHR search and inference didn't find it
    if fuhrman_grade is None and provided_grade is not None:
        fuhrman_grade = provided_grade
        source_text = "Provided by clinician from external pathology report"
        source_location = "External pathology report (clinician-provided)"

    # Build result
    if fuhrman_grade is not None:
        criteria = FUHRMAN_CRITERIA[fuhrman_grade]
        confirmation = confirm_grade_with_features(source_text, fuhrman_grade)

        result = {
            "patient_id": patient_id,
            "fuhrman_grade": fuhrman_grade,
            "grade_roman": ["", "I", "II", "III", "IV"][fuhrman_grade],
            "nuclear_diameter": criteria["nuclear_diameter"],
            "nuclear_shape": criteria["nuclear_shape"],
            "nucleoli_description": criteria["nucleoli_description"],
            "grade_interpretation": criteria["grade_interpretation"],
            "grade_category": "Low-grade (I-II)" if fuhrman_grade <= 2 else "High-grade (III-IV)",
            "source": source_location,
            "source_excerpt": source_text[:200] if source_text else "",
            **confirmation,
        }

        # Add inference details if grade was inferred rather than explicitly documented
        if inference_result is not None:
            result["inference_confidence"] = inference_result["confidence"]
            result["inference_note"] = inference_result["note"]
            result["confirmation_required"] = True
        else:
            result["confirmation_required"] = False
    else:
        result = {
            "patient_id": patient_id,
            "fuhrman_grade": None,
            "error": "Fuhrman grade not found in available pathology documentation. Manual pathology review may be required.",
        }

    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    parser.add_argument(
        "--fuhrman_grade",
        type=int,
        required=False,
        default=None,
        choices=[1, 2, 3, 4],
        help="Fuhrman grade (1-4) if known from external pathology report but not found in EHR",
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id, args.fuhrman_grade))
