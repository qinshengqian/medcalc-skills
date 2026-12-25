#!/usr/bin/env python3
"""
Injury Severity Score (ISS) Calculator

Calculates the ISS for a trauma patient based on diagnostic records,
examination reports, and admission data from the EHR database.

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


# AIS scoring rules based on Abbreviated Injury Scale (AIS) 2005/2008
# Keywords are checked in order; first match wins (most severe first).
# Each keyword entry is OR logic within the list.

AIS_KEYWORD_RULES = {
    "Head and Neck": [
        (["unsurvivable", "brain death", "decapitation"], 6, "Unsurvivable head/neck injury"),
        (["crush", "transection", "brainstem", "massive intracranial"], 5, "Critical head/neck injury"),
        (["epidural", "subdural", "subarachnoid", "intracranial", "cerebral contusion",
          "cerebral laceration", "basilar skull", "c-spine fracture", "cervical spine fracture",
          "spinal cord", "severe head injury", "severe traumatic brain injury",
          "severe tbi", "head injury with coma", "brain injury with coma",
          "coma with head", "facet dislocation", "facet subluxation",
          "subaxial cervical injury", "cervical fracture",
          "cervical dislocation", "unstable cervical"], 4, "Severe head/neck injury"),
        (["penetrating neck", "penetrating head", "depressed skull fracture", "vault fracture",
          "gcs", "skull fracture", "head injury", "traumatic brain injury", "tbi",
          "cervical", "c-spine"], 3, "Serious head/neck injury"),
        (["concussion", "loss of consciousness", "cerebrospinal fluid", "csf",
          "altered mental status", "altered mental status after trauma"], 2, "Moderate head/neck injury"),
        (["scalp laceration", "scalp wound", "minor head"], 1, "Minor head/neck injury"),
    ],
    "Face": [
        (["unsurvivable"], 6, "Unsurvivable face injury"),
        (["crush", "massive"], 5, "Critical face injury"),
        (["le fort iii", "lefort iii", "blowout", "orbital fracture", "complex facial fracture"], 4, "Severe face injury"),
        (["le fort i", "le fort ii", "lefort", "nasal fracture", "mandible fracture", "maxilla fracture", "zygoma fracture"], 3, "Serious face injury"),
        (["facial laceration", "periorbital swelling", "corneal", "dental"], 2, "Moderate face injury"),
        (["minor laceration", "abrasion"], 1, "Minor face injury"),
    ],
    "Chest": [
        (["unsurvivable", "aortic rupture", "aortic transection"], 6, "Unsurvivable chest injury"),
        (["flail chest", "tension pneumothorax", "great vessel", "myocardial rupture"], 5, "Critical chest injury"),
        (["massive hemothorax", "pulmonary laceration", "sternal fracture",
          "thoracic spine fracture", "thoracic burst",
          "t1 burst", "t2 burst", "t3 burst", "t4 burst", "t5 burst",
          "t6 burst", "t7 burst", "t8 burst", "t9 burst", "t10 burst",
          "t11 burst", "t12 burst",
          "burst fracture with retropuls",
          "burst fracture with canal", "burst fracture with plc",
          "burst fracture with posterior",
          "posterior ligamentous complex injury",
          "posterior ligamentous complex disruption",
          "plc disruption", "plc injury",
          "penetrating chest injury with",
          "penetrating thoracic"], 4, "Severe chest injury"),
        (["hemopneumothorax", "hemothorax", "pneumothorax", "suspected pneumothorax",
          "pulmonary contusion", "lung contusion", "rib fracture", "multiple rib",
          "decreased breath sounds", "asymmetric breath sounds", "intrathoracic",
          "intrathoracic bleeding", "thoracoabdominal", "penetrating chest",
          "rib fractures with pulmonary",
          "burst fracture", "thoracic compression fracture",
          "thoracic vertebral fracture", "vertebral body fracture",
          "thoracic vertebral compression"], 3, "Serious chest injury"),
        (["single rib", "chest wall contusion", "sternum contusion",
          "chest wall tenderness", "ecchymosis", "ecchymoses",
          "blunt chest trauma", "blunt chest"], 2, "Moderate chest injury"),
        (["chest abrasion", "chest wall pain"], 1, "Minor chest injury"),
    ],
    "Abdomen": [
        (["unsurvivable", "hepatic avulsion", "massive devascularization"], 6, "Unsurvivable abdominal injury"),
        (["rupture", "laceration major", "devascularization", "duodenal", "pancreatic"], 5, "Critical abdominal injury"),
        (["splenic injury grade", "liver injury grade", "hepatic injury grade",
          "bowel injury", "mesenteric injury", "solid organ laceration",
          "major vascular injury", "hemorrhagic shock due to penetrating abdominal",
          "severe abdominal injury",
          "penetrating abdominal injury with hemorrhagic shock",
          "lumbar burst fracture", "lumbar fracture with canal",
          "burst fracture with retropuls",
          "burst fracture with canal", "burst fracture with plc",
          "burst fracture with posterior",
          "l1 burst", "l2 burst", "l3 burst", "l4 burst", "l5 burst",
          "l1 fracture", "l2 fracture", "l3 fracture", "l4 fracture", "l5 fracture"], 4, "Severe abdominal injury"),
        (["intra-abdominal hemorrhage", "intra-abdominal free fluid", "hemoperitoneum",
          "splenic injury", "liver injury", "hepatic injury", "solid organ",
          "kidney injury", "bladder injury", "contusion", "hematoma",
          "suspected internal bleeding", "internal hemorrhage",
          "suspected internal hemorrhage", "guarding", "distended",
          "abdominal distension", "suspected intra-abdominal hemorrhage",
          "penetrating abdominal trauma", "penetrating abdominal injury",
          "penetrating thoracoabdominal trauma",
          "liver laceration", "hepatic laceration",
          "lumbar fracture", "lumbar burst"], 3, "Serious abdominal injury"),
        (["abdominal wall contusion", "abdominal pain"], 2, "Moderate abdominal injury"),
        (["abdominal abrasion"], 1, "Minor abdominal injury"),
    ],
    "Extremity (including pelvis)": [
        (["unsurvivable", "amputation above knee bilateral", "crush bilateral"], 6, "Unsurvivable extremity injury"),
        (["amputation above knee", "amputation proximal", "crush", "mangled",
          "traumatic amputation", "disarticulation"], 5, "Critical extremity injury"),
        (["pelvic ring disruption", "open-book pelvic", "open book pelvic",
          "pelvic fracture", "acetabular fracture", "acetabular",
          "dislocation hip"], 4, "Severe extremity injury - pelvis/acetabulum"),
        (["open fracture", "comminuted fracture", "femur fracture",
          "femoral fracture", "femoral shaft", "femur shaft",
          "tibia fracture", "open tibia", "open fibula",
          "dislocation"], 3, "Serious extremity injury - long bone/open fracture"),
        (["closed fracture", "simple fracture", "meniscus", "ligament tear",
          "forearm fracture", "fracture of left forearm",
          "fracture of right forearm", "radius fracture",
          "ulna fracture"], 2, "Moderate extremity injury"),
        (["sprain", "strain", "contusion extremity", "hematoma",
          "abrasion", "minor wound"], 1, "Minor extremity injury"),
    ],
    "External": [
        (["unsurvivable", "burns >90%", "full-thickness >80%"], 6, "Unsurvivable external injury"),
        (["full-thickness burns", "third-degree burns", "burns >40%",
          "hypothermia severe"], 5, "Critical external injury"),
        (["burns 20-40%", "blast wound major", "extensive blast"], 3, "Serious external injury"),
        (["partial-thickness burns", "second-degree burns", "blast wound",
          "multiple blast wound", "multiple shrapnel", "multiple laceration",
          "multiple soft-tissue wound", "deep soft-tissue",
          "multiple penetrating soft-tissue",
          "penetrating soft-tissue wounds"], 2, "Moderate external injury"),
        (["abrasion", "minor laceration", "contusion",
          "metabolic acidosis", "coagulopathy"], 1, "Minor external injury"),
    ],
}


def classify_injury_to_region(diagnosis_name: str) -> str:
    """Classify a diagnosis into one of the six ISS body regions.

    ISS convention: cervical spine -> Head & Neck; thoracic spine -> Chest;
    lumbar spine -> Abdomen. Spine-specific checks happen BEFORE generic
    'fracture'/'dislocation' in Extremity to avoid misclassification.
    """
    name_lower = diagnosis_name.lower()
    # Normalize en-dash and em-dash to hyphen for matching
    name_lower = name_lower.replace('\u2013', '-').replace('\u2014', '-')

    # Head and Neck keywords (includes cervical spine per ISS convention)
    head_neck_kw = ["scalp", "head", "intracranial", "skull", "concussion",
                    "brain", "subdural", "epidural", "subarachnoid",
                    "cervical spine", "cervical", "c-spine", "neck injury",
                    "penetrating neck", "subcutaneous emphysema",
                    "traumatic brain injury", "tbi",
                    "altered mental status", "coma", "unresponsive",
                    "mental status",
                    "c1 ", "c2 ", "c3 ", "c4 ", "c5 ", "c6 ", "c7 ",
                    "c1-", "c2-", "c3-", "c4-", "c5-", "c6-", "c7-",
                    "subaxial cervical",
                    "facet dislocation", "facet subluxation"]
    for kw in head_neck_kw:
        if kw in name_lower:
            return "Head and Neck"

    # Face keywords
    face_kw = ["facial", "face", "periorbital", "orbit", "nasal", "mandible",
               "maxilla", "zygoma", "dental", "eye", "le fort", "lefort"]
    for kw in face_kw:
        if kw in name_lower:
            return "Face"

    # Chest keywords (includes thoracic spine per ISS convention)
    chest_kw = ["hemopneumothorax", "hemothorax", "pneumothorax", "rib fracture",
                "rib", "pulmonary contusion", "lung contusion", "sternum",
                "chest", "thoracic", "flail", "aortic", "myocardial",
                "thoracoabdominal",
                "t1 ", "t2 ", "t3 ", "t4 ", "t5 ", "t6 ", "t7 ", "t8 ",
                "t9 ", "t10", "t11", "t12",
                "t1-", "t2-", "t3-", "t4-", "t5-", "t6-", "t7-", "t8-",
                "t9-", "t10-", "t11-", "t12-",
                "thoracic spine"]
    for kw in chest_kw:
        if kw in name_lower:
            return "Chest"

    # Abdomen keywords (includes lumbar spine per ISS convention)
    abdomen_kw = ["intra-abdominal", "abdominal", "hemoperitoneum", "splenic",
                  "liver", "hepatic", "bowel", "mesenteric", "pancrea",
                  "duodenal", "kidney", "bladder", "solid organ",
                  "lumbar spine", "lumbar",
                  "l1 ", "l2 ", "l3 ", "l4 ", "l5 ",
                  "l1-", "l2-", "l3-", "l4-", "l5-",
                  "burst fracture", "retropuls"]
    for kw in abdomen_kw:
        if kw in name_lower:
            return "Abdomen"

    # Extremity (including pelvis) keywords
    extremity_kw = ["pelvic", "pelvis", "femur", "femoral", "tibia", "fibula",
                    "humerus", "radius", "ulna", "ankle", "hip", "knee",
                    "shoulder", "elbow", "wrist", "fracture", "dislocation",
                    "amputation", "open wound", "sacroiliac", "pubic symphysis",
                    "forearm"]
    for kw in extremity_kw:
        if kw in name_lower:
            return "Extremity (including pelvis)"

    # External keywords
    external_kw = ["burn", "blast wound", "soft-tissue", "shrapnel", "laceration",
                   "abrasion", "contusion", "acidosis", "coagulopathy"]
    for kw in external_kw:
        if kw in name_lower:
            return "External"

    return "External"  # Default to external for unspecified injuries


def assign_ais_score(region: str, diagnosis_name: str) -> int:
    """
    Assign the highest applicable AIS score for an injury within a body region.
    Scans the AIS_KEYWORD_RULES for the region and returns the score of the
    first (most severe) matching rule.
    """
    name_lower = diagnosis_name.lower()
    # Normalize en-dash and em-dash to hyphen for matching
    name_lower = name_lower.replace('\u2013', '-').replace('\u2014', '-')
    rules = AIS_KEYWORD_RULES.get(region, [])

    for keywords, score, description in rules:
        for kw in keywords:
            if isinstance(kw, (list, tuple)):
                # AND logic: all sub-keywords must be present
                if all(sub in name_lower for sub in kw):
                    return score
            elif isinstance(kw, str):
                # OR logic: single keyword match
                if kw in name_lower:
                    return score

    return 1  # Default to minor if no rule matches


def compute_iss(ais_by_region: dict) -> dict:
    """
    Compute the Injury Severity Score from AIS scores by body region.

    ISS = sum of squares of the three highest AIS scores from different regions.
    If any AIS = 6, ISS = 75 automatically.
    """
    # Check for unsurvivable injury
    for region, score in ais_by_region.items():
        if score == 6:
            return {
                "iss": 75,
                "top_three_ais": [6, max(s for r, s in ais_by_region.items() if r != region) if len(ais_by_region) > 1 else 0, 0],
                "note": "ISS = 75 due to unsurvivable injury (AIS 6)"
            }

    # Sort AIS scores descending
    sorted_scores = sorted(ais_by_region.values(), reverse=True)
    top_three = sorted_scores[:3]

    # Pad with zeros if fewer than 3 regions have injuries
    while len(top_three) < 3:
        top_three.append(0)

    iss = sum(s ** 2 for s in top_three)

    return {
        "iss": iss,
        "top_three_ais": top_three
    }


def severity_label(iss_val: int) -> str:
    """Return severity label for ISS value."""
    if iss_val >= 75:
        return "UNSURVIVABLE"
    elif iss_val >= 50:
        return "CRITICAL"
    elif iss_val >= 25:
        return "SEVERE"
    elif iss_val >= 16:
        return "SERIOUS"
    elif iss_val >= 9:
        return "MODERATE"
    else:
        return "MINOR"


def split_multi_region_injury(injury_name: str) -> list:
    """Split injuries that span multiple ISS body regions into separate entries.
    Returns a list of (injury_name, region) tuples.
    """
    name_lower = injury_name.lower()
    name_lower = name_lower.replace('\u2013', '-').replace('\u2014', '-')
    splits = []

    # Thoracoabdominal injuries -> both Chest and Abdomen
    if "thoracoabdominal" in name_lower or ("chest and abdomen" in name_lower):
        splits.append((injury_name, "Chest"))
        splits.append((injury_name, "Abdomen"))
        return splits

    # If no split needed, classify normally
    region = classify_injury_to_region(injury_name)
    splits.append((injury_name, region))
    return splits


def classify_and_compute_iss(injury_list: list, label: str) -> dict:
    """Classify injuries into ISS body regions, assign AIS scores, and compute ISS."""
    ais_by_region = {
        "Head and Neck": 0,
        "Face": 0,
        "Chest": 0,
        "Abdomen": 0,
        "Extremity (including pelvis)": 0,
        "External": 0
    }

    injury_details = []

    for injury_name in injury_list:
        # Handle multi-region injuries (e.g., thoracoabdominal)
        region_splits = split_multi_region_injury(injury_name)

        for inj_name, region in region_splits:
            ais = assign_ais_score(region, inj_name)

            injury_details.append({
                "injury": inj_name,
                "region": region,
                "ais": ais
            })

            # Keep the highest AIS score per region
            if ais > ais_by_region[region]:
                ais_by_region[region] = ais

    iss_result = compute_iss(ais_by_region)
    result = {
        "injuries_classified": injury_details,
        "ais_by_region": ais_by_region,
        "top_three_ais": iss_result["top_three_ais"],
        "iss": iss_result["iss"],
    }
    if "note" in iss_result:
        result["note"] = iss_result["note"]
    return result


async def main(patient_id: str):
    """Main function to calculate ISS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Retrieve diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_class_name, diagnosis_source
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time
            """
        }
    )

    # Step 2: Retrieve admission record for additional injury details
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT admission_diagnosis, physical_examination, accessory_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY record_time DESC
                LIMIT 1
            """
        }
    )

    # Step 3: Retrieve examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_item_name, exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time
            """
        }
    )

    # Helper to parse SQL results from MCPManager
    def parse_sql_result(raw):
        """Parse the run_read_only_sql result format."""
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = raw
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return parsed
        return []

    diagnoses = parse_sql_result(diag_result)
    admissions = parse_sql_result(admit_result)
    exams = parse_sql_result(exam_result)

    # Collect all injury descriptions from diagnostic records
    injury_names = []
    for row in diagnoses:
        if isinstance(row, dict):
            name = row.get("diagnosis_name", "")
            cls = row.get("diagnosis_class_name", "")
            # Accept a broad range of diagnosis class names (case-insensitive)
            cls_lower = cls.lower() if cls else ""
            valid_classes = {"injury", "injury/trauma diagnosis", "trauma diagnosis",
                             "admitting diagnosis", "emergency diagnosis",
                             "admission diagnosis", "preliminary diagnosis", "ed diagnosis",
                             "discharge diagnosis", "icd diagnosis"}
            if cls_lower in valid_classes and name:
                injury_names.append(name)

    # Also parse admission diagnosis text for additional injuries
    for row in admissions:
        if isinstance(row, dict):
            adm_diag = row.get("admission_diagnosis", "")
            if adm_diag:
                for part in adm_diag.split(";"):
                    part = part.strip()
                    if part and part not in injury_names:
                        injury_names.append(part)

    # Also include exam conclusions as supplementary injury data
    for row in exams:
        if isinstance(row, dict):
            conclusion = row.get("exam_conclusion", "")
            if conclusion:
                for part in conclusion.split(";"):
                    part = part.strip()
                    if part and part not in injury_names:
                        injury_names.append(part)

    # Step 4: Detect multi-patient scenario
    patient_tag_pattern = re.compile(r'\(([A-Z]\d+)\)')
    patient_injuries = {}
    has_multi_patient = False

    for name in injury_names:
        match = patient_tag_pattern.search(name)
        if match:
            tag = match.group(1)
            has_multi_patient = True
            clean_name = patient_tag_pattern.sub('', name).strip()
            if tag not in patient_injuries:
                patient_injuries[tag] = []
            patient_injuries[tag].append(clean_name)

    if not has_multi_patient:
        patient_injuries = {patient_id: injury_names}

    # Step 5: Classify injuries and calculate ISS for each patient
    all_results = {}

    for tag, injuries in patient_injuries.items():
        all_results[tag] = classify_and_compute_iss(injuries, tag)

    # Step 6: Format and display results
    for tag, r in all_results.items():
        iss_val = r["iss"]
        sev = severity_label(iss_val)

        print("\n" + "=" * 65)
        print(f"INJURY SEVERITY SCORE (ISS) CALCULATION")
        print("=" * 65)
        print(f"Patient ID: {patient_id}  |  Tag: {tag}")
        print()
        print("Injuries Classified:")
        for det in r["injuries_classified"]:
            print(f"  \u2022 {det['injury']}")
            print(f"    \u2192 Region: {det['region']}, AIS = {det['ais']}")
        print()
        print("AIS by Body Region (highest):")
        print("-" * 50)
        for region, score in r["ais_by_region"].items():
            if score > 0:
                print(f"  {region:40s} AIS = {score}")
        print()
        top3 = r["top_three_ais"]
        print(f"Top 3 AIS scores: {top3}")
        print(f"ISS = {top3[0]}\u00b2 + {top3[1]}\u00b2 + {top3[2]}\u00b2 = {top3[0]**2} + {top3[1]**2} + {top3[2]**2} = {iss_val}")
        print()
        print(f"ISS = {iss_val} \u2192 {sev}")
        if iss_val >= 16:
            print("\u26a0 Major trauma (ISS \u2265 16)")
        if iss_val >= 25:
            print("\u26a0 Significantly increased mortality risk (ISS \u2265 25)")
        if iss_val >= 50:
            print("\u26a0 Critical injury burden (ISS \u2265 50)")
        print("=" * 65)

    # Summary table for multi-patient scenario
    if has_multi_patient and len(all_results) > 1:
        print("\n" + "=" * 65)
        print("ISS SUMMARY - ALL PATIENTS")
        print("=" * 65)
        print(f"{'Tag':8s} {'ISS':>5s} {'Severity':14s} {'Top 3 AIS':16s} {'Priority'}")
        print("-" * 65)

        sorted_results = sorted(all_results.items(), key=lambda x: x[1]['iss'], reverse=True)
        for tag, r in sorted_results:
            t3 = r["top_three_ais"]
            iss_val = r["iss"]
            sev = severity_label(iss_val)
            if iss_val >= 25:
                priority = "IMMEDIATE \u2192 OR/Resus"
            elif iss_val >= 16:
                priority = "URGENT \u2192 ICU/Resus"
            elif iss_val >= 9:
                priority = "DELAYED \u2192 Observation"
            else:
                priority = "MINIMAL \u2192 Ward/Discharge"
            print(f"{tag:8s} {iss_val:5d} {sev:14s} {str(t3):16s} {priority}")

    # Return the primary patient result (or all for multi-patient)
    if has_multi_patient and len(all_results) > 1:
        result = {
            "patient_id": patient_id,
            "multi_patient": True,
            "patients": all_results
        }
    else:
        tag = list(all_results.keys())[0]
        r = all_results[tag]
        result = {
            "patient_id": patient_id,
            "multi_patient": False,
            "injuries_classified": r["injuries_classified"],
            "ais_by_region": r["ais_by_region"],
            "top_three_ais": r["top_three_ais"],
            "iss": r["iss"]
        }
        if "note" in r:
            result["note"] = r["note"]

    await manager.cleanup()

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Injury Severity Score (ISS) for a trauma patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
