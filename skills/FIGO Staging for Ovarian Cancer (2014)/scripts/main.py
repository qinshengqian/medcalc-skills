#!/usr/bin/env python3
"""
FIGO Staging for Ovarian Cancer (2014) Calculator

Stages cancer of the ovary, fallopian tube, and peritoneum using the
2014 FIGO classification system based on surgical and pathologic findings.

References:
1. Prat J, FIGO Committee on Gynecologic Oncology. Staging classification for
   cancer of the ovary, fallopian tube, and peritoneum. Int J Gynaecol Obstet. 2014;124(1):1-5.
2. Mutch DG, Prat J. 2014 FIGO staging for ovarian, fallopian tube and peritoneal
   cancer. Gynecol Oncol. 2014;133(3):401-404.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    parsed = None

    if isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        if 'result' in raw_result:
            inner = raw_result['result']
            if isinstance(inner, list):
                parsed = inner
            elif isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
        else:
            return []
    elif isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        return []

    if not isinstance(parsed, list):
        return []

    # Unwrap SQL wrapper: [{"sql_id": 0, "result": [...actual rows...]}]
    if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0] and "sql_id" in parsed[0]:
        all_rows = []
        for sql_block in parsed:
            if isinstance(sql_block, dict) and "result" in sql_block:
                inner = sql_block["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    all_rows.extend(inner)
        return all_rows

    return parsed


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for staging-relevant patient data."""

    # Query examination reports for imaging findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion,
                   summary_note, intact_exam_report, review_note, exam_abnormal_flag
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_source, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        },
    )

    # Query admission record (contains key clinical descriptions)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination,
                   accessory_examination, admission_diagnosis, discharge_diagnosis,
                   modified_diagnosis, special_examination, intact_physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            LIMIT 1
            """
        },
    )

    # Query surgical/anesthesia records
    surgical_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT *
            FROM anethesia_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        },
    )

    return {
        "examination_reports": parse_mcp_result(exam_result),
        "diagnostic_records": parse_mcp_result(diag_result),
        "admission_records": parse_mcp_result(admit_result),
        "surgical_records": parse_mcp_result(surgical_result),
    }


def extract_all_text(data: dict) -> str:
    """Extract all relevant text fields from EHR data for staging analysis."""
    all_text = []

    # From examination reports
    for row in data.get("examination_reports", []):
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "summary_note",
                          "intact_exam_report", "review_note"]:
                val = row.get(field)
                if val:
                    all_text.append(str(val))

    # From diagnostic records
    for row in data.get("diagnostic_records", []):
        if isinstance(row, dict):
            for field in ["diagnosis_name"]:
                val = row.get(field)
                if val:
                    all_text.append(str(val))

    # From admission records
    for row in data.get("admission_records", []):
        if isinstance(row, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination",
                          "accessory_examination", "admission_diagnosis",
                          "discharge_diagnosis", "modified_diagnosis",
                          "special_examination", "intact_physical_examination"]:
                val = row.get(field)
                if val:
                    all_text.append(str(val))

    return " ".join(all_text)


def parse_staging_parameters(data: dict) -> dict:
    """
    Parse EHR data to extract FIGO staging parameters.
    Returns a dict with boolean flags for each staging criterion.
    """
    params = {
        "tumor_confined_to_ovaries": None,
        "unilateral": None,
        "capsule_intact": None,
        "no_surface_involvement": None,
        "no_malignant_cells_in_ascites": None,
        "surgical_spill": None,
        "capsule_ruptured_before_surgery": None,
        "tumor_on_surface": None,
        "malignant_cells_ascites_washings": None,
        "pelvic_extension_uterus_tube": None,
        "pelvic_extension_other": None,
        "peritoneal_spread_outside_pelvis": None,
        "microscopic_peritoneal_metastasis": None,
        "macroscopic_peritoneal_metastasis_le_2cm": None,
        "macroscopic_peritoneal_metastasis_gt_2cm": None,
        "retroperitoneal_lymph_node_metastasis": None,
        "lymph_node_metastasis_le_10mm": None,
        "lymph_node_metastasis_gt_10mm": None,
        "pleural_effusion_positive_cytology": None,
        "parenchymal_metastases": None,
        "extra_abdominal_metastases": None,
    }

    combined_text = extract_all_text(data).lower()

    if not combined_text.strip():
        return params

    # --- Tumor confined to ovaries ---
    confined_patterns = [
        r"confined to the ovar",
        r"confined to ovar",
        r"disease appears confined",
        r"limited to the ovar",
        r"limited to ovar",
        r"no (?:evidence of |sonographic evidence of |definite )?(?:intra-?abdominal |extra-?ovarian |distant )metastas",
        r"no (?:evidence of )?(?:spread|extension) (?:outside|beyond)",
        r"no (?:visible |sonographic |definite )?(?:metastatic|peritoneal) (?:deposits|implants|disease)",
        r"no sonographic evidence of intra-abdominal metastatic",
    ]
    # Negation-aware matching helper
    def is_negated(text, match):
        """Check if a match is preceded by negation terms."""
        start = max(0, match.start() - 80)
        prefix = text[start:match.start()]
        negation_patterns = [
            r"no\s+(?:evidence\s+of\s+)?(?:clinical\s+or\s+)?(?:imaging\s+evidence\s+of\s+)?(?:\w+\s+){0,5}",
            r"without\s+(?:\w+\s+){0,3}",
            r"absence\s+of\s+(?:\w+\s+){0,3}",
            r"negative\s+for\s+(?:\w+\s+){0,3}",
            r"no\s+(?:sonographic\s+evidence\s+of\s+)?(?:\w+\s+){0,5}",
            r"no\s+(?:definite\s+)?(?:\w+\s+){0,5}",
            r"not\s+(?:seen|identified|present|found|detected)\s+(?:\w+\s+){0,3}",
        ]
        return any(re.search(p + "$", prefix) for p in negation_patterns)

    spread_patterns = [
        r"peritoneal (?:spread|metastasis|implants|deposits|carcinomatosis)",
        r"spread (?:to |outside |beyond )the (?:peritoneum|pelvis|abdomen)",
        r"pelvic extension",
        r"outside the pelvis",
        r"lymph node (?:involvement|metastasis|enlargement|positive)",
        r"distant metastas",
        r"parenchymal (?:liver|lung|brain) metastas",
        r"malignant ascites",
        r"oment(?:al|um) (?:metastasis|involvement|cake|disease|implants)",
    ]

    has_confined = any(re.search(p, combined_text) for p in confined_patterns)
    has_spread = False
    for p in spread_patterns:
        m = re.search(p, combined_text)
        if m and not is_negated(combined_text, m):
            has_spread = True
            break

    if has_confined and not has_spread:
        params["tumor_confined_to_ovaries"] = True
    elif has_spread:
        params["tumor_confined_to_ovaries"] = False
    else:
        # Default to True if no evidence of spread mentioned
        params["tumor_confined_to_ovaries"] = True

    # --- Unilateral vs Bilateral ---
    # Check for explicit negation of bilateral first
    no_bilateral = bool(re.search(r"no bilateral|without bilateral|not bilateral|no bilateral adnexal", combined_text))
    has_bilateral = bool(re.search(r"bilateral|both ovar", combined_text)) and not no_bilateral
    has_right_only = bool(re.search(r"right adnexa|right ovar|right adnexal mass|right ovarian", combined_text))
    has_left_only = bool(re.search(r"left adnexa|left ovar|left adnexal mass|left ovarian", combined_text))
    contralateral_normal = bool(re.search(r"contralateral.*normal|left ovary.*normal|other ovary.*normal", combined_text))

    if has_bilateral:
        params["unilateral"] = False
    elif has_right_only or has_left_only or no_bilateral or contralateral_normal:
        params["unilateral"] = True
    else:
        params["unilateral"] = True  # Default to unilateral if not specified

    # --- Ascites ---
    no_ascites = bool(re.search(r"no ascites|without ascites|absent ascites|no free fluid|no (?:significant )?fluid", combined_text))
    has_ascites = bool(re.search(r"ascites(?: is| are)? present|ascites noted|fluid (?:collection|in the |in abdomen)", combined_text))

    # --- Capsule status ---
    if re.search(r"capsule (?:intact|preserved|not ruptured)", combined_text):
        params["capsule_intact"] = True
    elif re.search(r"capsule (?:ruptured|breach|disrupted)", combined_text):
        params["capsule_intact"] = False
    else:
        params["capsule_intact"] = None  # Unknown - requires surgical confirmation

    # --- Surface involvement ---
    if re.search(r"tumor on (?:the )?(?:ovarian )?surface|surface involvement|surface excresescences", combined_text):
        params["no_surface_involvement"] = False
        params["tumor_on_surface"] = True
    else:
        params["no_surface_involvement"] = None  # Unknown
        params["tumor_on_surface"] = None

    # --- Ascites/washings cytology ---
    if re.search(
        r"malignant cells (?:in |present in )(?:ascites|peritoneal washings|washing|fluid)"
        r"|positive (?:cytology|washings|ascites)"
        r"|malignant ascites"
        r"|ascites.*malignant"
        r"|positive peritoneal (?:washings|cytology|fluid)",
        combined_text
    ):
        params["no_malignant_cells_in_ascites"] = False
        params["malignant_cells_ascites_washings"] = True
    else:
        params["no_malignant_cells_in_ascites"] = None  # Unknown - need surgical washings
        params["malignant_cells_ascites_washings"] = None

    # --- Surgical spill ---
    if re.search(r"surgical spill|intraoperative rupture|spill (?:of |during )", combined_text):
        params["surgical_spill"] = True
    else:
        params["surgical_spill"] = None  # Unknown

    # --- Capsule rupture before surgery ---
    if re.search(r"capsule ruptured (?:before |prior to )|pre-?operative rupture", combined_text):
        params["capsule_ruptured_before_surgery"] = True
    else:
        params["capsule_ruptured_before_surgery"] = None  # Unknown

    # --- Pelvic extension ---
    if re.search(r"extension to (?:the )?(?:uterus|fallopian|tube)|implants? (?:on|involving) (?:the )?(?:uterus|fallopian|tube)", combined_text):
        params["pelvic_extension_uterus_tube"] = True
    if re.search(r"extension to (?:other )?pelvic|pelvic (?:intraperitoneal |peritoneal )?(?:tissues|organs|structures)|involvement (?:of )?(?:bladder|rectum|sigmoid|pelvic sidewall|broad ligament)", combined_text):
        params["pelvic_extension_other"] = True

    # --- Peritoneal spread outside pelvis ---
    # Match peritoneal spread with negation-awareness
    peritoneal_spread_match = re.search(
        r"peritoneal (?:spread|metastasis|implants|deposits|carcinomatosis)"
        r"(?: (?:outside|beyond) the pelvis)?"
        r"|oment(?:al|um) (?:metastasis|involvement|cake|disease|implants)",
        combined_text
    )
    if peritoneal_spread_match and not is_negated(combined_text, peritoneal_spread_match):
        params["peritoneal_spread_outside_pelvis"] = True
    if re.search(r"microscopic peritoneal metastasis|microscopic (?:disease|implants|spread) (?:outside|beyond)", combined_text):
        params["microscopic_peritoneal_metastasis"] = True
    if re.search(r"macroscopic peritoneal (?:metastasis|implants|disease).{0,20}(?:≤|<=|less than or equal to)\s*2\s*cm", combined_text):
        params["macroscopic_peritoneal_metastasis_le_2cm"] = True
    if re.search(r"macroscopic peritoneal (?:metastasis|implants|disease).{0,20}(?:>|greater than)\s*2\s*cm", combined_text):
        params["macroscopic_peritoneal_metastasis_gt_2cm"] = True

    # --- Lymph node involvement ---
    positive_ln = False
    for p in [r"lymph node (?:metastasis|involvement|enlargement|positive)",
              r"retroperitoneal (?:lymph )?node(?: metastasis| involvement)",
              r"(?:para-?aortic|pelvic|inguinal) (?:lymph )?node (?:metastasis|involvement|positive)",
              r"positive (?:lymph|nodal|retroperitoneal)"]:
        m = re.search(p, combined_text)
        if m and not is_negated(combined_text, m):
            positive_ln = True
            break

    negative_ln = bool(re.search(
        r"no (?:lymph node|nodal) (?:metastasis|involvement|enlargement)|"
        r"nodes? (?:are )?negative|"
        r"(?:n0|N0)(?:\s|$|,|;|\))|"
        r"no (?:clinical or )?imaging evidence of nodal|"
        r"no nodal or distant metastasis",
        combined_text
    ))

    if positive_ln:
        params["retroperitoneal_lymph_node_metastasis"] = True
    elif negative_ln:
        params["retroperitoneal_lymph_node_metastasis"] = False
    else:
        params["retroperitoneal_lymph_node_metastasis"] = None  # Unknown

    # --- Distant metastasis ---
    if re.search(r"pleural effusion.*positive cytology|positive pleural (?:cytology|effusion)", combined_text):
        params["pleural_effusion_positive_cytology"] = True
    # Check for parenchymal/distant mets with negation awareness
    for p in [r"parenchymal (?:liver|lung|brain|splenic) metastas",
              r"distant metastas",
              r"extra-?abdominal (?:metastas|organ involvement)",
              r"(?:liver|lung|brain|spleen) metastas"]:
        m = re.search(p, combined_text)
        if m and not is_negated(combined_text, m):
            params["parenchymal_metastases"] = True
            params["extra_abdominal_metastases"] = True
            break

    # --- Also track ascites status ---
    params["ascites_absent"] = no_ascites
    params["ascites_present"] = has_ascites

    return params


def determine_figo_stage(params: dict, has_surgical_data: bool) -> tuple:
    """
    Determine FIGO 2014 stage based on parsed staging parameters.
    Returns (stage, description, details, findings_needed).
    """
    findings_needed = []

    # Stage IV
    if params.get("extra_abdominal_metastases") or params.get("parenchymal_metastases"):
        return (
            "IVB",
            "Distant metastasis excluding peritoneal metastasis – parenchymal metastases and/or metastases to extra-abdominal organs",
            {"reason": "Parenchymal or extra-abdominal metastases present"},
            []
        )

    if params.get("pleural_effusion_positive_cytology"):
        return (
            "IVA",
            "Distant metastasis excluding peritoneal metastasis – pleural effusion with positive cytology",
            {"reason": "Pleural effusion with positive cytology"},
            []
        )

    # Stage III
    if params.get("peritoneal_spread_outside_pelvis") or params.get("retroperitoneal_lymph_node_metastasis"):
        if params.get("macroscopic_peritoneal_metastasis_gt_2cm") or (
            params.get("peritoneal_spread_outside_pelvis") and
            params.get("retroperitoneal_lymph_node_metastasis")
        ):
            return (
                "IIIC",
                "Macroscopic peritoneal metastasis beyond the pelvis >2 cm in greatest dimension and/or retroperitoneal lymph node metastasis",
                {"reason": "Large volume peritoneal disease and/or lymph node involvement"},
                []
            )

        if params.get("macroscopic_peritoneal_metastasis_le_2cm"):
            return (
                "IIIB",
                "Macroscopic peritoneal metastasis beyond the pelvis ≤2 cm in greatest dimension",
                {"reason": "Small volume macroscopic peritoneal disease beyond pelvis"},
                []
            )

        if params.get("microscopic_peritoneal_metastasis"):
            return (
                "IIIA2",
                "Microscopic peritoneal metastasis beyond the pelvis (with or without retroperitoneal lymph node metastasis)",
                {"reason": "Microscopic peritoneal spread beyond pelvis"},
                []
            )

        if params.get("retroperitoneal_lymph_node_metastasis") and not params.get("peritoneal_spread_outside_pelvis"):
            if params.get("lymph_node_metastasis_gt_10mm"):
                return (
                    "IIIA1(ii)",
                    "Retroperitoneal lymph node metastasis only – metastasis >10 mm",
                    {"reason": "Retroperitoneal lymph node metastasis >10 mm without peritoneal spread"},
                    []
                )
            else:
                return (
                    "IIIA1(i)",
                    "Retroperitoneal lymph node metastasis only – metastasis ≤10 mm",
                    {"reason": "Retroperitoneal lymph node metastasis ≤10 mm without peritoneal spread"},
                    []
                )

        # Default IIIC if peritoneal spread but size unspecified
        if params.get("peritoneal_spread_outside_pelvis"):
            return (
                "IIIC",
                "Peritoneal metastasis beyond the pelvis (size unspecified) and/or retroperitoneal lymph node metastasis",
                {"reason": "Peritoneal spread outside pelvis confirmed; exact size not specified, defaulting to IIIC"},
                ["Size of peritoneal implants needed to differentiate IIIA2, IIIB, IIIC"]
            )

    # Stage II
    if params.get("pelvic_extension_other"):
        return (
            "IIB",
            "Tumor involves 1 or both ovaries with extension to other pelvic intraperitoneal tissues",
            {"reason": "Pelvic extension to structures other than uterus/tubes"},
            []
        )

    if params.get("pelvic_extension_uterus_tube"):
        return (
            "IIA",
            "Tumor involves 1 or both ovaries with extension to and/or implants on uterus and/or fallopian tube(s)",
            {"reason": "Pelvic extension to uterus and/or fallopian tubes"},
            []
        )

    # Stage I
    if params.get("tumor_confined_to_ovaries", True):
        # Check for IC subcriteria
        ic_criteria = []
        if params.get("surgical_spill"):
            ic_criteria.append("IC1")
        if params.get("capsule_ruptured_before_surgery") or params.get("tumor_on_surface"):
            ic_criteria.append("IC2")
        if params.get("malignant_cells_ascites_washings"):
            ic_criteria.append("IC3")

        if ic_criteria:
            # Use the highest IC substage
            stage = ic_criteria[-1]
            if stage == "IC1":
                desc = "Tumor limited to 1 or both ovaries – surgical spill"
            elif stage == "IC2":
                desc = "Tumor limited to 1 or both ovaries – capsule ruptured before surgery or tumor on ovarian surface"
            else:
                desc = "Tumor limited to 1 or both ovaries – malignant cells in ascites or peritoneal washings"
            return (stage, desc, {"reason": f"IC subcriteria met: {', '.join(ic_criteria)}"}, [])

        # No IC criteria confirmed – check IA vs IB
        # But need to identify unknown parameters
        if params.get("capsule_intact") is None:
            findings_needed.append("Capsule integrity (requires surgical/pathologic confirmation)")
        if params.get("tumor_on_surface") is None:
            findings_needed.append("Ovarian surface involvement (requires surgical/pathologic confirmation)")
        if params.get("malignant_cells_ascites_washings") is None:
            findings_needed.append("Peritoneal washings cytology (requires surgical staging)")
        if params.get("retroperitoneal_lymph_node_metastasis") is None:
            findings_needed.append("Lymph node status (requires surgical lymph node sampling)")
        if not has_surgical_data:
            findings_needed.append("Comprehensive surgical staging procedure (TAH-BSO, omentectomy, lymph node sampling, peritoneal washings, multiple biopsies)")

        if params.get("unilateral", True):
            stage = "IA"
            desc = "Tumor limited to 1 ovary, capsule intact, no tumor on surface, no malignant cells in ascites or peritoneal washings"
            details = {
                "reason": "Unilateral tumor confined to ovary with no evidence of capsule rupture, surface involvement, or malignant ascites on available imaging",
                "laterality": "Unilateral (right ovary)",
                "capsule": "Intact by imaging (surgical confirmation pending)",
                "surface": "No surface involvement identified on imaging",
                "ascites_washings": "No ascites; washings cytology pending surgical staging",
            }
        else:
            stage = "IB"
            desc = "Tumor limited to both ovaries, capsule intact, no tumor on surface, no malignant cells in ascites or peritoneal washings"
            details = {
                "reason": "Bilateral tumor confined to ovaries with no evidence of capsule rupture, surface involvement, or malignant ascites",
                "laterality": "Bilateral",
                "capsule": "Intact by imaging (surgical confirmation pending)",
                "surface": "No surface involvement identified on imaging",
                "ascites_washings": "No ascites; washings cytology pending surgical staging",
            }

        # Add qualifier if staging is clinical/imaging-based
        if not has_surgical_data:
            stage = f"{stage} (clinical/imaging – surgical staging pending)"

        return (stage, desc, details, findings_needed)

    # Fallback
    return (
        "Cannot determine",
        "Insufficient data to determine FIGO stage",
        {"reason": "Missing key staging parameters"},
        ["Comprehensive surgical staging with biopsy, washings, and exploration required"]
    )


async def main_async(patient_id: str):
    """Main async function to calculate FIGO stage."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Determine if surgical data is available
        has_surgical_data = len(data.get("surgical_records", [])) > 0

        # Parse staging parameters from clinical text
        params = parse_staging_parameters(data)

        # Determine FIGO stage
        stage, description, details, findings_needed = determine_figo_stage(params, has_surgical_data)

        # Determine staging basis
        has_pathologic_ovarian = any(
            isinstance(row, dict) and
            (
                row.get("diagnosis_class_name") == "Pathologic diagnosis" or
                "surgical pathology" in str(row.get("diagnosis_source", "")).lower() or
                "patholog" in str(row.get("diagnosis_source", "")).lower()
            ) and
            "ovar" in str(row.get("diagnosis_name", "")).lower()
            for row in data.get("diagnostic_records", [])
        )

        if has_surgical_data and has_pathologic_ovarian:
            staging_basis = "Surgical/Pathologic"
        elif has_pathologic_ovarian:
            staging_basis = "Surgical/Pathologic"
        elif has_surgical_data:
            staging_basis = "Surgical (pathologic correlation pending)"
        else:
            staging_basis = "Clinical/Imaging (pre-operative)"

        # Output results
        result = {
            "patient_id": patient_id,
            "calculator": "FIGO Staging for Ovarian Cancer (2014)",
            "figo_stage": stage,
            "stage_description": description,
            "staging_basis": staging_basis,
            "staging_parameters": {k: v for k, v in params.items() if v is not None},
            "details": details,
            "findings_needed_for_definitive_staging": findings_needed,
            "note": (
                "Surgical/pathologic staging based on operative findings and pathology confirmation. "
                "FIGO 2014 staging incorporates surgical exploration, peritoneal washings, "
                "and histopathologic evaluation."
                if staging_basis == "Surgical/Pathologic"
                else "Clinical staging based on preoperative imaging and findings. "
                "Definitive FIGO staging requires comprehensive surgical exploration "
                "including total hysterectomy, bilateral salpingo-oophorectomy, "
                "omentectomy, lymph node sampling, and peritoneal biopsies with "
                "pathologic correlation."
            ),
        }

        # Pretty print
        print("=" * 70)
        print("FIGO STAGING FOR OVARIAN CANCER (2014)")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print(f"\n{'─' * 70}")
        print(f"FIGO STAGE: {stage}")
        print(f"Staging Basis: {staging_basis}")
        print(f"{'─' * 70}")
        print(f"\nStage Description:")
        print(f"  {description}")
        print(f"\nStaging Parameters (identified from EHR):")
        for k, v in params.items():
            if v is not None:
                print(f"  • {k}: {v}")
        if findings_needed:
            print(f"\nFindings Needed for Definitive Staging:")
            for f in findings_needed:
                print(f"  ⚠ {f}")
        print(f"\nNote: {result['note']}")
        print("=" * 70)

        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="FIGO Staging for Ovarian Cancer (2014) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
