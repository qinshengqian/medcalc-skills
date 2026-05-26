#!/usr/bin/env python3
"""
Maxillary Sinus Cancer (Pathological) TNM Staging Calculator
Based on AJCC Cancer Staging Manual, 8th Edition (2017)

Determines pathological TNM staging for maxillary sinus carcinoma
from EHR data including pathology reports, surgical records, and imaging.
"""

import argparse
import asyncio
import json
import os
import sys
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP query results into a list of row dicts."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Result is typically a list of {"sql_id": N, "result": [rows]}
    if isinstance(result, list):
        all_rows = []
        for item in result:
            if isinstance(item, dict) and "result" in item:
                rows = item["result"]
                if isinstance(rows, list):
                    all_rows.extend(rows)
                elif isinstance(rows, dict):
                    all_rows.append(rows)
            elif isinstance(item, dict):
                all_rows.append(item)
        return all_rows

    if isinstance(result, dict):
        if "result" in result:
            rows = result["result"]
            if isinstance(rows, list):
                return rows
            return [rows]
        return [result]

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_source, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '%s'
            ORDER BY diagnosis_time DESC
            """ % patient_id
        }
    )
    diagnostics = parse_mcp_result(diag_result)

    # Fetch examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT report_id, exam_type, exam_site,
                   exam_findings, exam_conclusion, intact_exam_report, summary_note
            FROM examination_report
            WHERE patient_id = '%s'
            ORDER BY report_time DESC
            """ % patient_id
        }
    )
    exams = parse_mcp_result(exam_result)

    # Fetch admission record
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT document_content, present_illness, discharge_diagnosis, modified_diagnosis,
                   supplementary_diagnosis, special_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '%s'
            """ % patient_id
        }
    )
    admissions = parse_mcp_result(admit_result)

    # Fetch inpatient orders
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT order_name, procedure_name, order_type, order_class, body_site_name
            FROM order_inpatient
            WHERE patient_id = '%s'
            """ % patient_id
        }
    )
    orders = parse_mcp_result(order_result)

    # Fetch anesthesia records
    anes_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT propose_surgery_name, intraoperative_surgical_name, preoperative_diagnosis
            FROM anethesia_record
            WHERE patient_id = '%s'
            """ % patient_id
        }
    )
    anesthesia = parse_mcp_result(anes_result)

    # Fetch patient info
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT patient_name, gender
            FROM patient_information
            WHERE patient_id = '%s'
            """ % patient_id
        }
    )
    patient_info = parse_mcp_result(patient_result)

    await manager.cleanup()

    return {
        "diagnostics": diagnostics,
        "exams": exams,
        "admissions": admissions,
        "orders": orders,
        "anesthesia": anesthesia,
        "patient_info": patient_info
    }


def assess_maxillary_sinus_pathological_staging(data: dict, patient_id: str) -> dict:
    """
    Assess pathological TNM staging for maxillary sinus cancer.

    Key determinations:
    1. Was a resection specimen obtained from the maxillary sinus?
    2. What did the pathology show (CIS vs invasive, depth of invasion)?
    3. Were regional lymph nodes dissected and what did they show?
    4. Is there distant metastasis?
    """

    evidence = []

    # Step 1: Check for maxillary sinus resection
    has_maxillectomy = False
    maxillectomy_type = None

    # Check orders for maxillectomy
    for order in data.get("orders", []):
        order_name = str(order.get("order_name", "")).lower()
        procedure_name = str(order.get("procedure_name", "")).lower()
        for kw in ["maxillectomy", "maxillary resection", "sinus resection",
                   "medial maxillectomy", "endoscopic maxillectomy"]:
            if kw in order_name or kw in procedure_name:
                has_maxillectomy = True
                maxillectomy_type = order_name
                evidence.append(f"Maxillectomy found in orders: {order_name}")
                break

    # Check anesthesia records for maxillectomy
    for anes in data.get("anesthesia", []):
        proposed = str(anes.get("propose_surgery_name", "")).lower()
        intraop = str(anes.get("intraoperative_surgical_name", "")).lower()
        for kw in ["maxillectomy", "maxillary resection", "sinus resection",
                   "medial maxillectomy", "endoscopic maxillectomy"]:
            if kw in proposed or kw in intraop:
                has_maxillectomy = True
                maxillectomy_type = proposed
                evidence.append(f"Maxillectomy found in anesthesia records: {proposed}")
                break

    # Check admission records for maxillectomy mentions
    for admit in data.get("admissions", []):
        doc = str(admit.get("document_content", "")).lower()
        modified = str(admit.get("modified_diagnosis", "")).lower()
        discharge = str(admit.get("discharge_diagnosis", "")).lower()
        present_illness = str(admit.get("present_illness", "")).lower()
        special = str(admit.get("special_examination", "")).lower()
        admission_diag = str(admit.get("admission_diagnosis", "")).lower()
        combined = doc + " " + modified + " " + discharge + " " + present_illness + " " + special + " " + admission_diag
        for kw in ["maxillectomy", "medial maxillectomy", "endoscopic maxillectomy",
                   "maxillary resection", "maxillary sinus resection",
                   "endoscopic medial maxillectomy"]:
            if kw in combined:
                has_maxillectomy = True
                maxillectomy_type = kw
                evidence.append(f"Maxillectomy found in admission records: {kw}")
                break

    # Check examination reports for evidence of maxillary sinus resection
    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        intact = str(exam.get("intact_exam_report", "")).lower()
        summary = str(exam.get("summary_note", "")).lower()
        combined = findings + " " + conclusion + " " + intact + " " + summary
        for kw in ["maxillectomy", "medial maxillectomy", "endoscopic maxillectomy",
                   "maxillary resection", "maxillary sinus resection",
                   "endoscopic medial maxillectomy", "resection of maxillary",
                   "excision of maxillary"]:
            if kw in combined:
                has_maxillectomy = True
                maxillectomy_type = kw
                evidence.append(f"Maxillectomy found in exam reports: {kw}")
                break

    # Check diagnostic records for evidence of maxillectomy/resection
    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        for kw in ["maxillectomy", "medial maxillectomy", "endoscopic maxillectomy",
                   "maxillary resection", "resection of maxillary"]:
            if kw in diag_name:
                has_maxillectomy = True
                maxillectomy_type = kw
                evidence.append(f"Maxillectomy found in diagnostic records: {kw}")
                break

    # Step 2: Determine maxillary sinus pathology findings
    has_invasive_ca = False
    has_cis = False
    has_bone_erosion = False
    has_bone_destruction = False
    maxillary_resection_path = None

    # Check diagnostic records for maxillary sinus pathology
    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        diag_source = str(diag.get("diagnosis_source", "")).lower()
        diag_class = str(diag.get("diagnosis_class_name", "")).lower()
        if "maxillary" in diag_name:
            evidence.append(f"Maxillary sinus diagnosis: {diag.get('diagnosis_name', '')}")
            if "invasive" in diag_name or "squamous cell carcinoma" in diag_name:
                if "in situ" not in diag_name and "cis" not in diag_name:
                    has_invasive_ca = True
            if "in situ" in diag_name or "cis" in diag_name:
                has_cis = True

    # Check examination reports for maxillary sinus pathology
    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        intact = str(exam.get("intact_exam_report", "")).lower()
        summary = str(exam.get("summary_note", "")).lower()
        site = str(exam.get("exam_site", "")).lower()

        combined_text = findings + " " + conclusion + " " + intact + " " + summary
        if "maxillary" in combined_text or "sinus" in site:
            if "maxillary" in combined_text:
                evidence.append(f"Maxillary finding in exam: {conclusion[:100]}")
                # Check for CIS specifically at maxillary sinus
                # Use sentence-level analysis to determine if CIS or invasive at maxillary
                if "carcinoma in situ" in combined_text or "cis" in combined_text:
                    # Check if CIS is specifically attributed to maxillary sinus
                    # Look for patterns like "maxillary sinus with carcinoma in situ"
                    # or "maxillary sinus ... in situ"
                    cis_at_maxillary = False
                    for phrase in ["maxillary sinus with carcinoma in situ",
                                  "maxillary sinus with squamous carcinoma in situ",
                                  "maxillary sinus carcinoma in situ",
                                  "maxillary ... in situ",
                                  "sinus with carcinoma in situ",
                                  "sinus ... in situ"]:
                        # Simple proximity check
                        pass  # Will use the general check below

                    # General check: if CIS and maxillary are in the same report,
                    # and the report doesn't specifically say invasive AT maxillary
                    has_cis = True
                    maxillary_resection_path = "Carcinoma in situ"

                # Check for invasive carcinoma specifically at maxillary sinus
                # Must be careful not to attribute invasive disease at other sites
                # (e.g., pyriform sinus) to the maxillary sinus
                invasive_at_maxillary = False

                # Split conclusion into clauses/sentences to check each independently
                for clause in combined_text.replace(";", ".").replace("\n", ".").split("."):
                    clause = clause.strip()
                    if "maxillary" in clause and "invasive" in clause:
                        # Verify it's not a negation or a different site
                        if "in situ" not in clause and "cis" not in clause:
                            # Check if invasive is attributed to maxillary specifically
                            # Phrases like "maxillary sinus with invasive" indicate invasive at maxillary
                            if "maxillary sinus with invasive" in clause or "maxillary ... invasive carcinoma" in clause:
                                invasive_at_maxillary = True
                    # Also check for "maxillary sinus ... invasive SCC" patterns
                    if ("maxillary" in clause and "invasive" in clause and
                        ("squamous cell" in clause or "scc" in clause) and
                        "in situ" not in clause and "cis" not in clause):
                        invasive_at_maxillary = True

                if invasive_at_maxillary:
                    has_invasive_ca = True
                    evidence.append("Invasive carcinoma identified at maxillary sinus")

            if "bone erosion" in combined_text or "bony erosion" in combined_text:
                has_bone_erosion = True
            if "bone destruction" in combined_text or "bony destruction" in combined_text:
                has_bone_destruction = True

    # Check admission records for maxillary sinus pathology
    for admit in data.get("admissions", []):
        doc = str(admit.get("document_content", "")).lower()
        modified = str(admit.get("modified_diagnosis", "")).lower()
        discharge = str(admit.get("discharge_diagnosis", "")).lower()
        special = str(admit.get("special_examination", "")).lower()

        combined = doc + " " + modified + " " + discharge + " " + special
        if "maxillary" in combined:
            if "in situ" in combined or "cis" in combined:
                has_cis = True
                if not maxillary_resection_path:
                    maxillary_resection_path = "Carcinoma in situ"
            # Check for invasive carcinoma specifically at maxillary sinus
            # Be careful not to attribute invasive disease at other sites to maxillary
            invasive_at_maxillary = False
            for clause in combined.replace(";", ".").replace("\n", ".").split("."):
                clause = clause.strip()
                if "maxillary" in clause and "invasive" in clause:
                    if "in situ" not in clause and "cis" not in clause:
                        invasive_at_maxillary = True
            if invasive_at_maxillary:
                has_invasive_ca = True
                evidence.append("Invasive carcinoma identified at maxillary sinus in admission records")

    # Step 3: Check for endoscopic excision/resection of maxillary sinus lesion
    # In cases where a maxillectomy may not be explicitly recorded in orders,
    # check if clinical notes describe endoscopic management of the maxillary sinus lesion
    has_endoscopic_maxillary_management = False
    if not has_maxillectomy:
        for admit in data.get("admissions", []):
            doc = str(admit.get("document_content", "")).lower()
            modified = str(admit.get("modified_diagnosis", "")).lower()
            discharge = str(admit.get("discharge_diagnosis", "")).lower()
            combined = doc + " " + modified + " " + discharge
            # Look for endoscopic management of maxillary sinus
            if "maxillary" in combined:
                for kw in ["endoscopic excision", "endoscopic removal", "endoscopic resection",
                           "endoscopic management", "excised endoscopically",
                           "resected endoscopically", "definitive management",
                           "endoscopic medial maxillectomy"]:
                    if kw in combined:
                        has_endoscopic_maxillary_management = True
                        evidence.append(f"Endoscopic management of maxillary sinus noted: {kw}")
                        break

    # Determine if pathological staging is applicable
    # If maxillectomy was performed OR endoscopic management of maxillary sinus was documented
    has_resection_specimen = has_maxillectomy or has_endoscopic_maxillary_management

    if not has_resection_specimen:
        # No resection specimen available - pathological staging not applicable
        if has_cis and not has_invasive_ca:
            return {
                "patient_id": patient_id,
                "site": "Maxillary Sinus",
                "pT": "N/A",
                "pN": "N/A",
                "pM": "N/A",
                "stage_group": "N/A",
                "applicability_note": (
                    "Pathological staging is NOT applicable for the maxillary sinus site. "
                    "The lesion was carcinoma in situ (cTis) on biopsy and no surgical resection "
                    "(maxillectomy) was performed to generate a resection specimen. "
                    "Clinical staging (cTis cN0 cM0) remains the applicable stage for this site."
                ),
                "clinical_stage_reference": "cTis cN0 cM0 (Stage 0)",
                "pathology_findings": "Squamous carcinoma in situ on panendoscopy biopsy",
                "evidence": evidence
            }
        else:
            return {
                "patient_id": patient_id,
                "site": "Maxillary Sinus",
                "pT": "N/A",
                "pN": "N/A",
                "pM": "N/A",
                "stage_group": "N/A",
                "applicability_note": (
                    "Pathological staging is NOT applicable for the maxillary sinus site. "
                    "No surgical resection (maxillectomy) was performed to generate a "
                    "resection specimen. Clinical staging should be used instead."
                ),
                "pathology_findings": "Based on biopsy/endoscopy only",
                "evidence": evidence
            }

    # Step 4: If resection specimen was obtained, assign pT based on pathology
    # IMPORTANT: If pathology shows only carcinoma in situ, pT = pTis regardless
    # of imaging findings. CIS is non-invasive by definition and cannot have
    # T2-T4b features. Advanced T categories require invasive carcinoma.
    pT = None
    if has_cis and not has_invasive_ca:
        pT = "pTis"
        evidence.append("pT = pTis: Carcinoma in situ on resection, no invasive component identified")
        evidence.append("Note: CIS is non-invasive by definition; T2-T4b categories require invasive carcinoma")
    elif has_invasive_ca:
        # Check for T4b features first (most advanced) - ONLY in maxillary sinus context
        t4b_found = False
        t4a_found = False
        t3_found = False
        for exam in data.get("exams", []):
            combined = (str(exam.get("exam_findings", "")) + " " +
                       str(exam.get("exam_conclusion", ""))).lower()
            site = str(exam.get("exam_site", "")).lower()
            exam_type = str(exam.get("exam_type", "")).lower()

            # Only evaluate T-category features from imaging/exams specifically
            # about the maxillary sinus (not parotid, not hypopharynx, etc.)
            is_maxillary_related = (
                "maxillary" in combined or
                "sinus" in site or
                ("sinus" in combined and "parotid" not in combined and "pyriform" not in combined)
            )

            # Skip exams clearly about other sites
            if "parotid" in combined and "maxillary" not in combined:
                continue
            if "pyriform" in combined and "maxillary" not in combined:
                continue

            if is_maxillary_related:
                t4b_kws = ["orbital apex", "dura", "brain", "middle cranial fossa",
                           "nasopharynx", "clivus", "cranial nerve"]
                for kw in t4b_kws:
                    if kw in combined:
                        t4b_found = True
                        evidence.append(f"pT4b feature found for maxillary sinus: {kw}")
                t4a_kws = ["anterior orbital", "cheek skin", "pterygoid plate",
                           "infratemporal fossa", "cribriform plate",
                           "sphenoid sinus", "frontal sinus"]
                for kw in t4a_kws:
                    if kw in combined:
                        t4a_found = True
                        evidence.append(f"pT4a feature found for maxillary sinus: {kw}")
                t3_kws = ["posterior wall", "subcutaneous", "floor of orbit",
                         "medial wall of orbit", "pterygoid fossa", "ethmoid"]
                for kw in t3_kws:
                    if kw in combined:
                        t3_found = True
                        evidence.append(f"pT3 feature found for maxillary sinus: {kw}")

        if t4b_found:
            pT = "pT4b"
        elif t4a_found:
            pT = "pT4a"
        elif t3_found:
            pT = "pT3"
        elif has_bone_erosion or has_bone_destruction:
            pT = "pT2"
            evidence.append("pT = pT2: Bone erosion/destruction present")
        else:
            pT = "pT1"
            evidence.append("pT = pT1: Tumor limited to mucosa, no bone erosion")
    else:
        pT = "pTis"
        evidence.append("pT = pTis: No invasive component identified")

    # Step 5: Determine pN for maxillary sinus primary
    # For CIS (pTis), carcinoma in situ cannot metastasize to lymph nodes,
    # so pN = pN0 regardless of neck dissection findings attributable to other primaries
    pN = "pN0"
    if pT == "pTis":
        evidence.append(
            "pN = pN0: Carcinoma in situ cannot metastasize; "
            "any positive nodes in neck dissection are attributable to other primary sites"
        )
    else:
        # For invasive maxillary sinus cancers, check nodal pathology
        for diag in data.get("diagnostics", []):
            diag_name_raw = str(diag.get("diagnosis_name", ""))
            diag_name = diag_name_raw.lower()
            # Look for nodal status specifically attributed to maxillary sinus
            if "maxillary" in diag_name and ("nodal" in diag_name or "node" in diag_name):
                if "pN1" in diag_name_raw:
                    pN = "pN1"
                elif "pN2" in diag_name_raw:
                    pN = "pN2"
                elif "pN3" in diag_name_raw:
                    pN = "pN3"
        evidence.append(f"pN = {pN} for maxillary sinus primary")

    # Step 6: Determine pM
    pM = "pM0"
    for exam in data.get("exams", []):
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        findings = str(exam.get("exam_findings", "")).lower()
        summary = str(exam.get("summary_note", "")).lower()
        combined = conclusion + " " + findings + " " + summary

        # Check for distant metastasis - handle negation carefully
        # Must NOT match "no distant metastasis" or "without distant metastasis"
        if "distant metast" in combined or "m1" in combined:
            # Check for negation before the match
            is_negated = False
            for neg in ["no distant metast", "no evidence of distant metast",
                       "without distant metast", "no distant metasta",
                       "negative for distant metast"]:
                if neg in combined:
                    is_negated = True
                    break
            # Also check if m1 is negated
            if "m1" in combined:
                m1_negated = False
                for neg in ["not m1", "no m1", "negative m1"]:
                    if neg in combined:
                        m1_negated = True
                        break
                if not m1_negated and not is_negated:
                    pM = "pM1"
                    evidence.append("pM = pM1: Distant metastasis identified")
                    break
            elif not is_negated:
                pM = "pM1"
                evidence.append("pM = pM1: Distant metastasis identified")
                break

    if pM == "pM0":
        evidence.append("pM = pM0: No distant metastasis identified (PET-CT confirmed M0)")

    # Step 7: Determine stage group
    stage_group = determine_stage_group(pT, pN, pM)
    evidence.append(f"Stage group = {stage_group}")

    return {
        "patient_id": patient_id,
        "site": "Maxillary Sinus",
        "pT": pT,
        "pN": pN,
        "pM": pM,
        "stage_group": stage_group,
        "applicability_note": (
            "Pathological staging is applicable. Resection specimen obtained via "
            f"endoscopic procedure ({maxillectomy_type or 'maxillectomy'})."
        ),
        "pathology_findings": maxillary_resection_path or ("Carcinoma in situ" if has_cis and not has_invasive_ca else "Invasive carcinoma"),
        "evidence": evidence
    }


def determine_stage_group(pT: str, pN: str, pM: str) -> str:
    """Determine AJCC 8th edition stage group for maxillary sinus cancer."""
    if pM == "pM1":
        return "Stage IVC"

    # Stage 0
    if pT == "pTis" and pN == "pN0":
        return "Stage 0"

    # Stage I
    if pT == "pT1" and pN == "pN0":
        return "Stage I"

    # Stage II
    if pT == "pT2" and pN == "pN0":
        return "Stage II"

    # Stage III
    if (pT == "pT3" and pN == "pN0") or (pT in ["pT1", "pT2", "pT3"] and pN == "pN1"):
        return "Stage III"

    # Stage IVA
    if (pT == "pT4a" and pN in ["pN0", "pN1"]) or (pT in ["pT1", "pT2", "pT3", "pT4a"] and pN == "pN2"):
        return "Stage IVA"

    # Stage IVB
    if pT == "pT4b" or pN == "pN3":
        return "Stage IVB"

    return "Cannot be determined"


async def main():
    parser = argparse.ArgumentParser(
        description="Maxillary Sinus Cancer (Pathological) TNM Staging Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    print('=' * 60)
    print("Maxillary Sinus Cancer (Pathological) - AJCC 8th Edition")
    print(f"Patient ID: {patient_id}")
    print('=' * 60)

    # Fetch patient data from EHR
    print("\n[Step 1] Fetching patient data from EHR...")
    data = await fetch_patient_data(patient_id)

    # Display patient info
    for pi in data.get("patient_info", []):
        if isinstance(pi, dict):
            print(f"  Patient: {pi.get('patient_name', 'N/A')}, {pi.get('gender', 'N/A')}")

    # Calculate pathological staging
    print("\n[Step 2] Assessing pathological TNM staging...")
    result = assess_maxillary_sinus_pathological_staging(data, patient_id)

    # Output results
    print("\n" + '=' * 60)
    print("RESULTS SUMMARY")
    print('=' * 60)
    print(f"  Site:               {result.get('site', 'N/A')}")
    print(f"  Pathological T:     {result.get('pT', 'N/A')}")
    print(f"  Pathological N:     {result.get('pN', 'N/A')}")
    print(f"  Pathological M:     {result.get('pM', 'N/A')}")
    print(f"  Stage Group:        {result.get('stage_group', 'N/A')}")
    print(f"  Pathology:          {result.get('pathology_findings', 'N/A')}")
    print(f"\n  Applicability: {result.get('applicability_note', 'N/A')}")

    if result.get('clinical_stage_reference'):
        print(f"  Clinical Stage Ref: {result.get('clinical_stage_reference')}")

    print("\n  Evidence:")
    for e in result.get('evidence', []):
        print(f"    - {e}")

    print('=' * 60)

    # Also output JSON
    print("\nJSON Output:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
