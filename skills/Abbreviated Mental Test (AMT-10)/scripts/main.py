#!/usr/bin/env python3
"""
Abbreviated Mental Test (AMT-10) Calculator

Calculates the AMT-10 score based on patient EHR data.
The AMT-10 consists of 10 questions, each scored 0 or 1.
Total score range: 0-10.

Score interpretation:
  8-10: Normal cognition
  6-7: Borderline / possible impairment
  0-5: Likely cognitive impairment
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP and return list of row dicts."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle the MCP response format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else []
        return parsed

    # Handle dict with result key
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        return inner if isinstance(inner, list) else []

    return parsed if isinstance(parsed, list) else []


def score_amt10(clinical_data):
    """
    Score the AMT-10 based on extracted clinical data.

    AMT-10 Items:
    1. Age - How old are you?
    2. Time - What is the time (to nearest hour)?
    3. Address recall - Remember and recall a given address
    4. Year - What year is it?
    5. Place - Where are you now? (recognize hospital/place)
    6. Person recognition - Recognize 2 persons (doctor, nurse)
    7. Date of birth - What is your date of birth?
    8. WW1 start year - When did WW1 start? (1914)
    9. Monarch/President - Who is the current monarch/president?
    10. Count backwards 20-1

    Each item scores 1 if correct, 0 if incorrect.
    """
    scores = {}
    details = {}

    # Item 1: Age
    if clinical_data.get("knows_age", False):
        scores["age"] = 1
        details["age"] = "Correctly states age"
    else:
        scores["age"] = 0
        details["age"] = "Unable to state age correctly"

    # Item 2: Time (nearest hour)
    if clinical_data.get("oriented_time", False):
        scores["time"] = 1
        details["time"] = "Correctly states time to nearest hour"
    else:
        scores["time"] = 0
        details["time"] = "Incorrect time / disoriented to time"

    # Item 3: Address recall
    if clinical_data.get("address_recall", False):
        scores["address_recall"] = 1
        details["address_recall"] = "Able to recall given address after delay"
    else:
        scores["address_recall"] = 0
        details["address_recall"] = "Unable to recall given address after delay"

    # Item 4: Year
    if clinical_data.get("oriented_year", False):
        scores["year"] = 1
        details["year"] = "Correctly states current year"
    else:
        scores["year"] = 0
        details["year"] = "Incorrect year / disoriented to year"

    # Item 5: Place/Hospital
    if clinical_data.get("oriented_place", False):
        scores["place"] = 1
        details["place"] = "Correctly identifies current place/hospital"
    else:
        scores["place"] = 0
        details["place"] = "Does not recognize current place/hospital"

    # Item 6: Person recognition (recognize 2 persons)
    if clinical_data.get("recognizes_persons", False):
        scores["person_recognition"] = 1
        details["person_recognition"] = "Able to recognize 2 persons (e.g., doctor, nurse)"
    else:
        scores["person_recognition"] = 0
        details["person_recognition"] = "Unable to reliably recognize 2 persons"

    # Item 7: Date of birth
    if clinical_data.get("knows_dob", False):
        scores["date_of_birth"] = 1
        details["date_of_birth"] = "Correctly states date of birth"
    else:
        scores["date_of_birth"] = 0
        details["date_of_birth"] = "Unable to state date of birth correctly"

    # Item 8: WW1 start year (1914)
    if clinical_data.get("knows_ww1_year", False):
        scores["ww1_year"] = 1
        details["ww1_year"] = "Correctly states WW1 start year (1914)"
    else:
        scores["ww1_year"] = 0
        details["ww1_year"] = "Unable to state WW1 start year"

    # Item 9: Current monarch/president
    if clinical_data.get("knows_monarch", False):
        scores["monarch_president"] = 1
        details["monarch_president"] = "Correctly identifies current monarch/president"
    else:
        scores["monarch_president"] = 0
        details["monarch_president"] = "Unable to identify current monarch/president"

    # Item 10: Count backwards from 20 to 1
    if clinical_data.get("count_backwards", False):
        scores["count_backwards"] = 1
        details["count_backwards"] = "Able to count backwards from 20 to 1"
    else:
        scores["count_backwards"] = 0
        details["count_backwards"] = "Unable to count backwards from 20 to 1"

    total = sum(scores.values())
    return total, scores, details


def interpret_score(total):
    """Interpret the AMT-10 total score."""
    if total >= 8:
        return "Normal cognition (score 8-10). No significant cognitive impairment detected."
    elif total >= 6:
        return "Borderline / possible cognitive impairment (score 6-7). Further assessment recommended."
    else:
        return "Likely cognitive impairment (score 0-5). Detailed evaluation warranted. Patient self-report may be unreliable."


def extract_clinical_data(patient_info, admission_data, exam_data, vital_data):
    """
    Extract AMT-10 relevant clinical data from EHR records.
    Parses free-text clinical documentation to determine scoring for each item.
    """
    clinical = {
        "knows_age": None,
        "oriented_time": None,
        "address_recall": None,
        "oriented_year": None,
        "oriented_place": None,
        "recognizes_persons": None,
        "knows_dob": None,
        "knows_ww1_year": None,
        "knows_monarch": None,
        "count_backwards": None,
    }

    # Combine all text fields for parsing
    text_fields = []

    for record in exam_data:
        if record.get("exam_findings"):
            text_fields.append(record["exam_findings"])
        if record.get("exam_conclusion"):
            text_fields.append(record["exam_conclusion"])

    for record in admission_data:
        if record.get("physical_examination"):
            text_fields.append(record["physical_examination"])
        if record.get("present_illness"):
            text_fields.append(record["present_illness"])

    combined_text = " ".join(text_fields).lower()

    # === Pre-parse orientation patterns ===
    # Detect "impaired orientation (missed X and Y)" pattern where specific
    # domains are listed as missed; domains NOT listed are presumed intact.
    missed_domains = set()
    orientation_match = re.search(
        r"impaired\s+orientation\s*\(\s*missed\s+(.+?)\s*\)", combined_text
    )
    if orientation_match:
        missed_text = orientation_match.group(1)
        if re.search(r"person|self|name|identity", missed_text):
            missed_domains.add("person")
        if re.search(r"place|hospital|floor|location|where", missed_text):
            missed_domains.add("place")
        if re.search(r"time|hour|day|date|month|year", missed_text):
            missed_domains.add("time")
            if re.search(r"year", missed_text):
                missed_domains.add("year")

    # Detect explicit orientation statements
    oriented_domains = set()
    oriented_match = re.search(
        r"oriented\s+to\s+(.+?)(?:\.|;|$)", combined_text
    )
    if oriented_match:
        oriented_text = oriented_match.group(1)
        if re.search(r"person|self|name", oriented_text):
            oriented_domains.add("person")
        if re.search(r"place|hospital|location", oriented_text):
            oriented_domains.add("place")
        if re.search(r"time", oriented_text):
            oriented_domains.add("time")
        if re.search(r"year", oriented_text):
            oriented_domains.add("year")

    # Determine if person-oriented: if "impaired orientation (missed ...)" lists
    # domains but person is NOT listed, the patient IS oriented to person.
    person_oriented = False
    if orientation_match and "person" not in missed_domains:
        person_oriented = True
    if "person" in oriented_domains:
        person_oriented = True

    # --- Item 1: Age ---
    if re.search(r"knows?\s+age|states?\s+age|correct.*age|oriented.*self", combined_text):
        clinical["knows_age"] = True
    elif re.search(r"does not know.*age|unable.*state.*age|age.*incorrect|incorrect.*age", combined_text):
        clinical["knows_age"] = False
    # If patient knows DOB and is oriented to self, infer age knowledge
    if clinical["knows_age"] is None and re.search(r"able\s+to\s+state.*date\s+of\s+birth|recalls.*personal.*details|oriented.*to.*self", combined_text):
        clinical["knows_age"] = True
    # If oriented to person (knows who they are), infer age knowledge
    if clinical["knows_age"] is None and person_oriented:
        clinical["knows_age"] = True

    # --- Item 2: Time (nearest hour) ---
    if re.search(r"incorrect.*time|disoriented.*time|time.*incorrect", combined_text):
        clinical["oriented_time"] = False
    elif re.search(r"oriented.*time(?!.*disoriented)|correct.*time|knows.*time", combined_text):
        clinical["oriented_time"] = True
    if re.search(r"disoriented\s+to\s+time", combined_text):
        clinical["oriented_time"] = False
    # From pre-parsed orientation: missed time domain
    if clinical["oriented_time"] is None and "time" in missed_domains:
        clinical["oriented_time"] = False
    # If explicitly oriented to time
    if clinical["oriented_time"] is None and "time" in oriented_domains:
        clinical["oriented_time"] = True

    # --- Item 3: Address recall ---
    if re.search(r"able\s+to\s+state.*address|states?\s+home\s+address|recalls?\s+address|recalled.*address|address.*recall.*intact", combined_text):
        clinical["address_recall"] = True
    elif re.search(r"unable\s+to\s+(recall|state).*address|cannot\s+recall.*address|recall.*impaired|failed.*recall", combined_text):
        clinical["address_recall"] = False
    # If recall is noted as impaired without specifying address, be cautious
    if clinical["address_recall"] is None and re.search(r"recall.*impaired", combined_text):
        clinical["address_recall"] = False
    # "memory deficits on (immediate|short-term) recall" implies address recall impaired
    if clinical["address_recall"] is None and re.search(r"memory\s+deficits?.*recall|deficits?.*immediate\s+recall|impaired.*recall|recall.*deficits?", combined_text):
        clinical["address_recall"] = False

    # --- Item 4: Year ---
    if re.search(r"disoriented.*year|year.*incorrect|does not know.*year|incorrect.*year", combined_text):
        clinical["oriented_year"] = False
    elif re.search(r"oriented.*year(?!.*disoriented)|correct.*year|knows.*year", combined_text):
        clinical["oriented_year"] = True
    if re.search(r"disoriented\s+to.*(current\s+)?year", combined_text):
        clinical["oriented_year"] = False
    # From pre-parsed orientation: missed year domain
    if clinical["oriented_year"] is None and "year" in missed_domains:
        clinical["oriented_year"] = False
    # If explicitly oriented to year
    if clinical["oriented_year"] is None and "year" in oriented_domains:
        clinical["oriented_year"] = True

    # --- Item 5: Place/Hospital ---
    if re.search(r"incorrect.*place|does not (know|recogni[sz]e).*place|disoriented.*place|disoriented.*hospital|does not know.*hospital", combined_text):
        clinical["oriented_place"] = False
    elif re.search(r"oriented.*place(?!.*disoriented)|recogni[sz]e.*hospital|knows.*hospital|correct.*place", combined_text):
        clinical["oriented_place"] = True
    if re.search(r"incorrect\s+on\s+place", combined_text):
        clinical["oriented_place"] = False
    # From pre-parsed orientation: missed place/hospital domain
    if clinical["oriented_place"] is None and "place" in missed_domains:
        clinical["oriented_place"] = False
    # If explicitly oriented to place
    if clinical["oriented_place"] is None and "place" in oriented_domains:
        clinical["oriented_place"] = True

    # --- Item 6: Person recognition ---
    if re.search(r"recogni[sz]es?.*person|able.*recogni[sz]e.*(doctor|nurse|staff)|correct.*recogni[sz]e", combined_text):
        clinical["recognizes_persons"] = True
    elif re.search(r"does not recogni[sz]e|unable.*recogni[sz]e.*person|incorrect.*person|confusional.*state", combined_text):
        clinical["recognizes_persons"] = False
    # If oriented to person (knows who they are), can likely recognize 2 persons
    if clinical["recognizes_persons"] is None and person_oriented:
        clinical["recognizes_persons"] = True
    # In the context of delirium with disorientation AND person not oriented
    if clinical["recognizes_persons"] is None:
        if re.search(r"delirium", combined_text) and re.search(r"disoriented", combined_text) and not person_oriented:
            clinical["recognizes_persons"] = False

    # --- Item 7: Date of birth ---
    if re.search(r"knows?\s+date\s+of\s+birth|knows?\s+dob|able\s+to\s+state.*(date\s+of\s+birth|dob)|states?\s+date\s+of\s+birth|recalls.*personal.*details", combined_text):
        clinical["knows_dob"] = True
    elif re.search(r"does not know.*date of birth|unable.*state.*dob|dob.*incorrect|incorrect.*dob", combined_text):
        clinical["knows_dob"] = False
    if "knows age and date of birth" in combined_text:
        clinical["knows_dob"] = True
    # If oriented to person (knows own identity), infer DOB knowledge
    if clinical["knows_dob"] is None and person_oriented:
        clinical["knows_dob"] = True

    # --- Item 8: WW1 year (1914) ---
    if re.search(r"knows?\s+ww1|correct.*1914|world war.*correct", combined_text):
        clinical["knows_ww1_year"] = True
    elif re.search(r"unable.*ww1|incorrect.*ww1|does not know.*war", combined_text):
        clinical["knows_ww1_year"] = False
    # If disoriented to year and time, unlikely to know WW1 year
    if clinical["knows_ww1_year"] is None:
        if clinical["oriented_year"] is False and clinical["oriented_time"] is False:
            clinical["knows_ww1_year"] = False

    # --- Item 9: Current monarch/president ---
    if re.search(r"knows?\s+(current\s+)?(monarch|president)|correct.*(monarch|president)|correct.*leader|correct.*national.*leader", combined_text):
        clinical["knows_monarch"] = True
    elif re.search(r"unable.*(monarch|president)|does not know.*(monarch|president)|incorrect.*(monarch|president|leader|national)", combined_text):
        clinical["knows_monarch"] = False
    if re.search(r"incorrect\s+on.*(current\s+)?(national\s+)?leader", combined_text):
        clinical["knows_monarch"] = False
    # If severely disoriented, unlikely to know current head of state
    if clinical["knows_monarch"] is None:
        if clinical["oriented_year"] is False and clinical["oriented_place"] is False:
            clinical["knows_monarch"] = False

    # --- Item 10: Count backwards from 20 to 1 ---
    if re.search(r"able\s+to\s+count\s+backward|count.*backward.*correct|successfully.*backward|correctly.*count.*backward", combined_text):
        clinical["count_backwards"] = True
    elif re.search(r"unable\s+to\s+count\s+backward|cannot\s+count\s+backward|struggl.*count|count.*backward.*impaired|incorrect.*count.*backward", combined_text):
        clinical["count_backwards"] = False
    if "struggled" in combined_text and "count" in combined_text:
        clinical["count_backwards"] = False
    if "unable to complete" in combined_text or "cannot count backward" in combined_text:
        clinical["count_backwards"] = False
    # Impaired attention strongly suggests inability to perform serial tasks like counting backwards
    if clinical["count_backwards"] is None and re.search(r"impaired\s+attention|attention\s+deficits?|attention.*impaired", combined_text):
        clinical["count_backwards"] = False

    # Convert None to False for any remaining undocumented items
    for key in clinical:
        if clinical[key] is None:
            clinical[key] = False

    return clinical


async def main():
    parser = argparse.ArgumentParser(description='Abbreviated Mental Test (AMT-10) Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient information
        patient_info = await execute_sql(manager, f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
        """)

        # Query admission records
        admission_data = await execute_sql(manager, f"""
            SELECT patient_id, physical_examination, present_illness, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
                AND is_valid = true
            ORDER BY record_time DESC LIMIT 5
        """)

        # Query examination reports (cognitive assessments and related evaluations)
        exam_data = await execute_sql(manager, f"""
            SELECT patient_id, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
                AND is_valid = true
                AND (exam_item_name ILIKE '%cognitive%'
                     OR exam_item_name ILIKE '%mental%'
                     OR exam_item_name ILIKE '%sedation%'
                     OR exam_item_name ILIKE '%assessment%'
                     OR exam_item_name ILIKE '%observation%'
                     OR exam_item_name ILIKE '%pain%')
            ORDER BY report_time DESC LIMIT 15
        """)

        # If no specific cognitive exams found, get all recent exams
        if not exam_data:
            exam_data = await execute_sql(manager, f"""
                SELECT patient_id, exam_findings, exam_conclusion, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                    AND is_valid = true
                ORDER BY report_time DESC LIMIT 10
            """)

        # Query vital signs
        vital_data = await execute_sql(manager, f"""
            SELECT patient_id, measure_time, temperature, pulse, heart_rate,
                   systolic_pressure, diastolic_pressure, breathe
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 5
        """)

        # Extract clinical data relevant to AMT-10
        clinical = extract_clinical_data(patient_info, admission_data, exam_data, vital_data)

        # Calculate AMT-10 score
        total_score, item_scores, item_details = score_amt10(clinical)

        # Interpret the score
        interpretation = interpret_score(total_score)

        # Determine clinical context from data
        combined_conclusion = " ".join([
            r.get("exam_conclusion", "") or "" for r in exam_data
        ] + [
            r.get("admission_diagnosis", "") or "" for r in admission_data
        ]).lower()

        delirium_present = bool(re.search(r"delirium(?!.*risk.*without.*delirium)", combined_conclusion) and not re.search(r"without.*delirium|no.*delirium", combined_conclusion))
        chronic_impairment = bool(re.search(r"chronic.*cognitive.*impairment|dementia|pre.?existing.*impairment", combined_conclusion))
        cognitive_risk = bool(re.search(r"cognitive.*impairment|delirium.*risk", combined_conclusion))

        # Prepare output
        output = {
            "patient_id": patient_id,
            "assessment": "Abbreviated Mental Test (AMT-10)",
            "item_scores": item_scores,
            "item_details": item_details,
            "total_score": total_score,
            "max_score": 10,
            "interpretation": interpretation,
            "clinical_context": {
                "chronic_cognitive_impairment": chronic_impairment,
                "delirium_present": delirium_present,
                "delirium_risk": cognitive_risk,
                "self_report_reliability": "Unreliable" if total_score < 8 else "Potentially reliable"
            }
        }

        print(json.dumps(output, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
