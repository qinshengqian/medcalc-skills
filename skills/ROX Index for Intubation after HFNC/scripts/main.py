#!/usr/bin/env python3
"""
ROX Index for Intubation after HFNC Calculator

Predicts high-flow nasal cannula (HFNC) failure/need for intubation.
Formula: ROX Index = (SpO2 / FiO2) / Respiratory Rate

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import re
import sys
import psycopg2
import psycopg2.extras


def get_db_connection():
    """Get PostgreSQL database connection from environment or default DSN."""
    dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    return psycopg2.connect(dsn)


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch vital signs, lab data, admission record, and orders from EHR."""
    conn = get_db_connection()
    conn.set_session(readonly=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    try:
        # Get ALL vital signs records to identify pre-intubation vitals
        cur.execute("""
            SELECT breathe, measure_time
            FROM vital_signs
            WHERE patient_id = %s
              AND breathe IS NOT NULL
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY measure_time DESC
        """, (patient_id,))
        vitals_rows = [dict(row) for row in cur.fetchall()]

        # Get ALL ABG rows (including pH, etc.) so we can capture context comments
        # from any row in the report (e.g., pH row may say 'Prior to intubation')
        cur.execute("""
            SELECT test_item_name, test_result, comment, report_time
            FROM laboratory_result
            WHERE patient_id = %s
              AND test_report_name ILIKE '%%arterial blood gas%%'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
        """, (patient_id,))
        abg_rows = [dict(row) for row in cur.fetchall()]

        # Get Clinical Measurements rows (SpO2, FiO2 from non-ABG sources)
        cur.execute("""
            SELECT test_item_name, test_result, comment, report_time
            FROM laboratory_result
            WHERE patient_id = %s
              AND test_report_name ILIKE '%%Clinical Measurements%%'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                test_item_name ILIKE '%%SpO2%%'
                OR test_item_name ILIKE '%%FiO2%%'
              )
            ORDER BY report_time DESC
        """, (patient_id,))
        clinical_meas_rows = [dict(row) for row in cur.fetchall()]

        # Get admission record for FiO2/SpO2 info in clinical notes
        cur.execute("""
            SELECT accessory_examination, special_examination, physical_examination
            FROM admission_record
            WHERE patient_id = %s
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY record_time DESC
            LIMIT 1
        """, (patient_id,))
        admission_rows = [dict(row) for row in cur.fetchall()]

        # Get respiratory support orders to determine intubation time and FiO2
        cur.execute("""
            SELECT order_name, specification, order_begin_time, order_end_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = %s
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                specification ILIKE '%%FiO2%%'
                OR order_name ILIKE '%%oxygen%%'
                OR order_name ILIKE '%%HFNC%%'
                OR order_name ILIKE '%%high flow%%'
                OR order_name ILIKE '%%nasal cannula%%'
                OR order_name ILIKE '%%ventilat%%'
                OR order_name ILIKE '%%CPAP%%'
                OR order_name ILIKE '%%BiPAP%%'
                OR order_name ILIKE '%%NIV%%'
                OR order_name ILIKE '%%noninvasive%%'
              )
            ORDER BY order_begin_time DESC
        """, (patient_id,))
        order_rows = [dict(row) for row in cur.fetchall()]

        return {
            "vitals": vitals_rows,
            "abg": abg_rows,
            "clinical_meas": clinical_meas_rows,
            "admission": admission_rows,
            "orders": order_rows
        }
    finally:
        cur.close()
        conn.close()


def estimate_spo2_from_pao2(pao2: float) -> float:
    """
    Estimate SpO2 from PaO2 using a simplified oxyhemoglobin dissociation curve.
    """
    if pao2 <= 40:
        return 75.0
    elif pao2 <= 50:
        return 75.0 + (pao2 - 40) * 1.0
    elif pao2 <= 60:
        return 85.0 + (pao2 - 50) * 0.5
    elif pao2 <= 70:
        return 90.0 + (pao2 - 60) * 0.3
    elif pao2 <= 80:
        return 93.0 + (pao2 - 70) * 0.2
    elif pao2 <= 100:
        return 95.0 + (pao2 - 80) * 0.1
    else:
        return min(98.0, 97.0 + (pao2 - 100) * 0.01)


def parse_fio2_from_text(text: str, prefer_initial: bool = False):
    """Extract FiO2 value from clinical text. Returns decimal form (e.g., 0.80).

    If prefer_initial is True and the text contains arrow notation (e.g., 'FiO2 0.50->0.80'),
    return the initial value (before escalation) which represents the HFNC-period FiO2.
    Otherwise, return the first FiO2 value found.
    Handles approximate values like '~0.80' or 'approximately 0.80'.
    """
    if not text:
        return None
    # Check for arrow notation first
    arrow_match = re.search(r'FiO2\s+(\d+\.?\d*)[\u2192\-]+>(\d+\.?\d*)', text, re.IGNORECASE)
    if arrow_match:
        try:
            initial_val = float(arrow_match.group(1))
            escalated_val = float(arrow_match.group(2))
            if initial_val > 1:
                initial_val = initial_val / 100.0
            if escalated_val > 1:
                escalated_val = escalated_val / 100.0
            if prefer_initial:
                return initial_val
            return escalated_val
        except (ValueError, TypeError):
            pass
    # Fallback: single FiO2 value (handles optional ~ or 'approximately' prefix)
    match = re.search(r'FiO2\s+[~]?(?:approximately\s+)?(\d+\.?\d*)', text, re.IGNORECASE)
    if match:
        try:
            val = float(match.group(1))
            if val > 1:
                return val / 100.0
            return val
        except (ValueError, TypeError):
            pass
    # Also try pattern: 'high FiO2 (~0.80)' or 'FiO2 (~0.80)'
    match2 = re.search(r'(?:high\s+)?FiO2\s*\([~]?(\d+\.?\d*)\)', text, re.IGNORECASE)
    if match2:
        try:
            val = float(match2.group(1))
            if val > 1:
                return val / 100.0
            return val
        except (ValueError, TypeError):
            pass
    return None


def parse_spo2_from_text(text: str, prefer_hfnc: bool = False):
    """Extract SpO2 value from clinical text.

    If prefer_hfnc=True, preferentially returns the SpO2 value that appears
    after a mention of HFNC/high-flow nasal cannula in the text.
    Otherwise, returns the last SpO2 value found (most current in clinical narratives).
    """
    if not text:
        return None

    if prefer_hfnc:
        # Find SpO2 values that appear after HFNC/high-flow mentions
        hfnc_split = re.split(r'(?:high-flow nasal cannula|HFNC)', text, flags=re.IGNORECASE)
        if len(hfnc_split) > 1:
            for segment in reversed(hfnc_split[1:]):
                match = re.search(r'SpO2\s+(\d+)', segment, re.IGNORECASE)
                if match:
                    try:
                        return float(match.group(1))
                    except (ValueError, TypeError):
                        pass

    # Find all SpO2 values and return the last one (most current)
    matches = re.findall(r'SpO2\s+(\d+)', text, re.IGNORECASE)
    if matches:
        try:
            return float(matches[-1])
        except (ValueError, TypeError):
            pass
    return None


def is_post_intubation_text(text: str) -> bool:
    """Check if clinical text describes post-intubation/ventilator settings."""
    if not text:
        return False
    return bool(re.search(
        r'(on ventilator|on mechanical ventilation|on vent|mechanically ventilated|intubated and|post.intubation|PEEP\s+\d)',
        text, re.IGNORECASE
    ))


def is_pre_intubation_text(text: str) -> bool:
    """Check if clinical text describes pre-intubation/HFNC settings."""
    if not text:
        return False
    return bool(re.search(
        r'(pre-intubation|hfnc|high.flow nasal|before intubat|prior to intubat|noninvasive|on hfnc|on high.flow|niv|nasal cannula|high.flow oxygen|cpap|non.rebreather|rebreather mask)',
        text, re.IGNORECASE
    ))


def calculate_rox_index(spo2: float, fio2: float, respiratory_rate: int) -> dict:
    """
    Calculate the ROX Index.
    Formula: ROX Index = (SpO2 / FiO2) / Respiratory Rate
    """
    if fio2 <= 0 or respiratory_rate <= 0:
        return {"error": "FiO2 and respiratory rate must be positive values."}

    rox_index = (spo2 / fio2) / respiratory_rate

    if rox_index < 3.85:
        risk_level = "High Risk"
        interpretation = (
            "ROX < 3.85: High risk of HFNC failure. "
            "Prepare for early intubation or escalate NIV per local protocol."
        )
    elif rox_index < 4.88:
        risk_level = "Indeterminate"
        interpretation = (
            "ROX 3.85-4.87: Indeterminate risk. "
            "Optimize HFNC (increase flow, coach closed-mouth breathing, minimize leaks). "
            "Treat underlying cause and reassess in 1-2 hours."
        )
    else:
        risk_level = "Low Risk"
        interpretation = (
            "ROX >= 4.88: Low risk of HFNC failure. "
            "Continue HFNC; wean FiO2 as tolerated; reevaluate every 2-4 hours."
        )

    return {
        "rox_index": round(rox_index, 2),
        "risk_level": risk_level,
        "interpretation": interpretation,
        "inputs": {
            "spo2": spo2,
            "fio2": fio2,
            "respiratory_rate": respiratory_rate
        }
    }


# Test item names that carry FiO2 values
FIO2_NAMES = {"FiO2", "FiO2 (reported)", "FiO2 (at sampling)"}
# Test item names that carry PaO2 values
PAO2_NAMES = {"PaO2", "PaO2 (arterial)", "pO2 (arterial)", "pO2", "pO2, arterial"}
# Test item names that carry SpO2 values
SPO2_NAMES = {"SpO2", "Oxyhemoglobin saturation (SaO2)"}
# Regex patterns for identifying pre-intubation / HFNC context in test_item_name
PRE_INTUB_ITEM_PATTERNS = re.compile(
    r'(prior to intubat|pre.intubat|before intubat|on hfnc|on high.flow)',
    re.IGNORECASE
)


def main(patient_id: str, fio2_override: float = None, spo2_override: float = None, rr_override: int = None):
    """Main function to compute ROX Index for a given patient."""
    print(f"=" * 60)
    print(f"ROX Index for Intubation after HFNC")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch patient data from EHR
    data = fetch_patient_data(patient_id)

    # Find intubation time from orders to identify pre-intubation vitals
    intubation_time = None
    order_rows = data.get("orders", [])
    if order_rows and isinstance(order_rows, list):
        for item in order_rows:
            order_name = (item.get("order_name", "") or "").lower()
            if any(kw in order_name for kw in ["mechanical ventilation", "intubat", "ventilat"]):
                intubation_time = item.get("order_begin_time")
                break

    # Parse vitals for respiratory rate
    # If patient is intubated, use pre-intubation vitals for ROX Index
    vitals_rows = data.get("vitals", [])
    resp_rate = None
    vitals_source = ""

    if vitals_rows and isinstance(vitals_rows, list) and len(vitals_rows) > 0:
        selected_vitals = None
        if intubation_time is not None:
            for v in vitals_rows:
                mt = v.get("measure_time")
                if mt is not None and mt < intubation_time:
                    selected_vitals = v
                    break
        if selected_vitals is None:
            selected_vitals = vitals_rows[0]
            vitals_source = " (most recent)"
        else:
            vitals_source = " (pre-intubation)"
        try:
            breathe_val = selected_vitals.get("breathe", None)
            if breathe_val is not None:
                breathe_str = str(breathe_val).strip()
                num_match = re.search(r'[\d.]+', breathe_str)
                if num_match:
                    resp_rate = int(float(num_match.group()))
        except (ValueError, TypeError, AttributeError):
            pass

    # ── PRIORITY LOGIC FOR ROX INDEX ──
    # The ROX Index is specifically for the HFNC period. We must prefer
    # pre-intubation / HFNC-context values over post-escalation values.

    # Step A: Parse ABG data
    # First, build a report_time -> combined-comments map from ALL ABG rows
    # (including pH, etc.) so context from any row propagates to all rows
    # at the same report_time.
    abg_rows = data.get("abg", [])
    rt_context = {}
    if abg_rows and isinstance(abg_rows, list):
        for item in abg_rows:
            rt = item.get("report_time")
            cmt = item.get("comment", "") or ""
            # Only combine comments for rows that share a non-null report_time.
            # When report_time is null, each row uses only its own comment
            # to avoid mixing pre/post-intubation context across unrelated rows.
            if rt is not None:
                if rt not in rt_context:
                    rt_context[rt] = []
                rt_context[rt].append(cmt)

    abg_fio2 = None
    abg_fio2_pre_intubation = None
    pao2 = None
    pao2_pre_intubation = None
    abg_spo2 = None
    abg_fio2_is_post_intubation = False
    abg_fio2_is_pre_intubation = False

    if abg_rows and isinstance(abg_rows, list):
        for item in abg_rows:
            try:
                name = item.get("test_item_name", "")
                result_val = item.get("test_result", "")
                comment = item.get("comment", "") or ""
                # Use combined comments from all rows at the same report_time.
                # When report_time is null, use only this row's own comment
                # to avoid mixing pre/post-intubation context across unrelated rows.
                rt = item.get("report_time")
                if rt is not None:
                    combined_comments = " | ".join(rt_context.get(rt, []))
                else:
                    combined_comments = comment
                # Check pre-intubation context in BOTH the combined_comments AND the test_item_name
                is_pre = bool(re.search(
                    r'(pre-intubation|hfnc|high.flow nasal|before intubat|prior to intubat|noninvasive ventilation|during noninvasive|on hfnc|on high.flow|niv|nasal cannula|high.flow oxygen|cpap|non.rebreather|rebreather mask|on non.rebreather)',
                    combined_comments, re.IGNORECASE
                )) or bool(PRE_INTUB_ITEM_PATTERNS.search(name))
                is_post = bool(re.search(
                    r'(post.intubation|intubated|on mechanical ventilation|on ventilator|on mv|peep|invasive mechanical)',
                    combined_comments, re.IGNORECASE
                ))

                if name in FIO2_NAMES:
                    parsed_fio2 = float(str(result_val).strip())
                    if parsed_fio2 > 1:
                        parsed_fio2 = parsed_fio2 / 100.0
                    if is_pre:
                        abg_fio2_pre_intubation = parsed_fio2
                        abg_fio2_is_pre_intubation = True
                    if not is_post:
                        abg_fio2 = parsed_fio2  # prefer non-post-intubation
                    elif abg_fio2 is None:
                        abg_fio2 = parsed_fio2  # fallback to post-intubation
                    abg_fio2_is_post_intubation = abg_fio2_is_post_intubation or is_post
                elif name in PAO2_NAMES:
                    pao2_val = float(str(result_val).strip())
                    if is_pre:
                        pao2_pre_intubation = pao2_val
                    if not is_post:
                        pao2 = pao2_val
                    elif pao2 is None:
                        pao2 = pao2_val
                elif name in SPO2_NAMES or re.search(r'^SpO2', name, re.IGNORECASE):
                    abg_spo2 = float(str(result_val).strip())
                    # If this SpO2 item name or comment mentions pre-intubation context,
                    # also try to extract FiO2 from the comment (e.g., 'Measured on high FiO2 (~0.80) prior to intubation.')
                    if is_pre and abg_fio2_pre_intubation is None:
                        parsed_fio2_from_comment = parse_fio2_from_text(comment)
                        if parsed_fio2_from_comment is not None:
                            abg_fio2_pre_intubation = parsed_fio2_from_comment
                            abg_fio2_is_pre_intubation = True
                            if not is_post:
                                abg_fio2 = parsed_fio2_from_comment
                                abg_fio2_is_post_intubation = False

                # Also parse FiO2 from comment text
                parsed = parse_fio2_from_text(comment)
                if parsed is not None:
                    if abg_fio2 is None or (not is_post and abg_fio2_is_post_intubation):
                        abg_fio2 = parsed
                        abg_fio2_is_post_intubation = is_post
                    elif is_pre and not abg_fio2_is_pre_intubation:
                        abg_fio2 = parsed
                        abg_fio2_is_pre_intubation = True
            except (ValueError, TypeError, AttributeError):
                pass

    # If we found a pre-intubation FiO2, prefer it over post-intubation value
    if abg_fio2_pre_intubation is not None:
        abg_fio2 = abg_fio2_pre_intubation
    if pao2_pre_intubation is not None:
        pao2 = pao2_pre_intubation

    # Step A2: Process Clinical Measurements rows (SpO2/FiO2 from non-ABG sources)
    # These may contain pre-intubation SpO2 and FiO2 values documented separately
    clinical_meas_rows = data.get("clinical_meas", [])
    cm_spo2 = None
    cm_spo2_source = None
    cm_fio2 = None
    cm_fio2_source = None
    cm_fio2_pre_intubation = None

    if clinical_meas_rows and isinstance(clinical_meas_rows, list):
        for item in clinical_meas_rows:
            try:
                name = item.get("test_item_name", "")
                result_val = item.get("test_result", "")
                comment = item.get("comment", "") or ""

                # Determine pre/post-intubation context from item name and comment
                combined_text = f"{name} {comment}"
                is_pre = bool(re.search(
                    r'(pre-intubation|hfnc|high.flow nasal|before intubat|prior to intubat|noninvasive|on hfnc|on high.flow|niv|nasal cannula|high.flow oxygen|cpap|non.rebreather|rebreather mask|pre.oxygen|supplemental oxygen)',
                    combined_text, re.IGNORECASE
                )) or bool(PRE_INTUB_ITEM_PATTERNS.search(name))
                is_post = bool(re.search(
                    r'(post.intubation|intubated|on mechanical ventilation|on ventilator|on mv|peep|invasive mechanical)',
                    combined_text, re.IGNORECASE
                ))

                if re.search(r'^SpO2', name, re.IGNORECASE):
                    spo2_val = float(str(result_val).strip())
                    # Prefer pre-intubation SpO2 values, especially those on HFNC
                    if is_pre and not is_post:
                        cm_spo2 = spo2_val
                        cm_spo2_source = f"Clinical Measurements ({name})"
                    elif cm_spo2 is None:
                        cm_spo2 = spo2_val
                        cm_spo2_source = f"Clinical Measurements ({name})"

                    # Extract FiO2 from comment if available (e.g., 'Measured on high FiO2 (~0.80) prior to intubation.')
                    if is_pre and not is_post:
                        parsed_fio2 = parse_fio2_from_text(comment)
                        if parsed_fio2 is not None:
                            cm_fio2_pre_intubation = parsed_fio2
                            cm_fio2 = parsed_fio2
                            cm_fio2_source = f"Clinical Measurements ({name} comment)"

                elif re.search(r'^FiO2', name, re.IGNORECASE):
                    parsed_fio2 = float(str(result_val).strip())
                    if parsed_fio2 > 1:
                        parsed_fio2 = parsed_fio2 / 100.0
                    if is_pre and not is_post:
                        cm_fio2_pre_intubation = parsed_fio2
                        cm_fio2 = parsed_fio2
                        cm_fio2_source = f"Clinical Measurements ({name})"
                    elif cm_fio2 is None:
                        cm_fio2 = parsed_fio2
                        cm_fio2_source = f"Clinical Measurements ({name})"
            except (ValueError, TypeError, AttributeError):
                pass

    # Prefer pre-intubation clinical measurement FiO2 over any ABG FiO2
    if cm_fio2_pre_intubation is not None:
        abg_fio2 = cm_fio2_pre_intubation
        abg_fio2_pre_intubation = cm_fio2_pre_intubation
        abg_fio2_is_pre_intubation = True
        abg_fio2_is_post_intubation = False
    # Also use clinical measurement SpO2 if it's from a pre-intubation context
    if cm_spo2 is not None:
        abg_spo2 = cm_spo2

    # Step B: Parse admission record
    admission_rows = data.get("admission", [])
    adm_spo2_source = None
    adm_fio2_source = None
    fio2 = None
    spo2 = None
    adm_fio2_is_post_intubation = False

    if admission_rows and isinstance(admission_rows, list):
        # First pass: fields with pre-intubation/HFNC context only
        for rec in admission_rows:
            for field_name in ["accessory_examination", "special_examination", "physical_examination"]:
                text = rec.get(field_name, "") or ""
                if is_pre_intubation_text(text) and not is_post_intubation_text(text):
                    if spo2 is None:
                        parsed_spo2 = parse_spo2_from_text(text, prefer_hfnc=True)
                        if parsed_spo2 is not None:
                            spo2 = parsed_spo2
                            adm_spo2_source = f"{field_name} (pre-intubation HFNC)"
                    if fio2 is None:
                        parsed_fio2 = parse_fio2_from_text(text, prefer_initial=True)
                        if parsed_fio2 is not None:
                            fio2 = parsed_fio2
                            adm_fio2_source = f"{field_name} (pre-intubation HFNC)"

        # Second pass: if still missing, search all fields
        if spo2 is None or fio2 is None:
            for rec in admission_rows:
                for field_name in ["accessory_examination", "special_examination", "physical_examination"]:
                    text = rec.get(field_name, "") or ""
                    post_intub = is_post_intubation_text(text)
                    # For FiO2: skip if post-intubation context (we'll prefer ABG)
                    if fio2 is None and not post_intub:
                        parsed_fio2 = parse_fio2_from_text(text, prefer_initial=True)
                        if parsed_fio2 is not None:
                            fio2 = parsed_fio2
                            adm_fio2_source = field_name
                    elif fio2 is None and post_intub:
                        parsed_fio2 = parse_fio2_from_text(text, prefer_initial=True)
                        if parsed_fio2 is not None:
                            fio2 = parsed_fio2
                            adm_fio2_source = f"{field_name} (POST-INTUBATION)"
                            adm_fio2_is_post_intubation = True
                    if spo2 is None and not post_intub:
                        parsed_spo2 = parse_spo2_from_text(text)
                        if parsed_spo2 is not None:
                            spo2 = parsed_spo2
                            adm_spo2_source = field_name

    # Step C: If admission record FiO2 is post-intubation, prefer pre-intubation ABG FiO2
    if adm_fio2_is_post_intubation and abg_fio2_pre_intubation is not None:
        fio2 = abg_fio2_pre_intubation
        adm_fio2_source = "ABG (pre-intubation / HFNC-period)"
        adm_fio2_is_post_intubation = False

    # Step C2: If Clinical Measurements has a more specific pre-intubation SpO2, prefer it
    if cm_spo2 is not None and cm_spo2_source is not None:
        spo2 = cm_spo2
        adm_spo2_source = cm_spo2_source

    # Step D: Order specification (fallback for FiO2)
    if fio2 is None and order_rows and isinstance(order_rows, list):
        for item in order_rows:
            try:
                spec = item.get("specification", "") or ""
                parsed_fio2 = parse_fio2_from_text(spec)
                if parsed_fio2 is not None:
                    fio2 = parsed_fio2
                    adm_fio2_source = "order specification"
                    break
            except (ValueError, TypeError, AttributeError):
                pass

    # Step E: Fall back to ABG values
    if fio2 is None:
        fio2 = abg_fio2
        if abg_fio2_is_pre_intubation:
            adm_fio2_source = "ABG (pre-intubation / HFNC-period)"
        elif abg_fio2_is_post_intubation:
            adm_fio2_source = "ABG (POST-INTUBATION - may not reflect HFNC-period FiO2)"
        elif abg_fio2 is not None:
            adm_fio2_source = adm_fio2_source or "ABG"
    if spo2 is None:
        spo2 = abg_spo2

    # If SpO2 not available, estimate from PaO2
    if spo2 is None and pao2 is not None:
        spo2 = estimate_spo2_from_pao2(pao2)
        print(f"\nNote: SpO2 not directly recorded; estimated from PaO2 = {pao2} mmHg -> SpO2 ~ {spo2:.0f}%")

    # Apply command-line overrides (for when EHR values don't reflect HFNC period)
    if fio2_override is not None:
        fio2 = fio2_override
        adm_fio2_source = "manual override (clinical input)"
        print(f"\nNote: FiO2 overridden to {fio2:.2f} via command-line argument.")
    if spo2_override is not None:
        spo2 = spo2_override
        adm_spo2_source = "manual override (clinical input)"
        print(f"Note: SpO2 overridden to {spo2:.0f}% via command-line argument.")
    if rr_override is not None:
        resp_rate = rr_override
        vitals_source = " (manual override - clinical input)"
        print(f"Note: Respiratory Rate overridden to {resp_rate} via command-line argument.")

    # Validate inputs
    missing = []
    if spo2 is None:
        missing.append("SpO2 (or PaO2 for estimation)")
    if fio2 is None:
        missing.append("FiO2")
    if resp_rate is None or resp_rate == 0:
        missing.append("Respiratory Rate")

    if missing:
        print(f"\nERROR: Missing required inputs: {', '.join(missing)}")
        print("Cannot calculate ROX Index without all required values.")
        return

    # Display inputs with sources
    print(f"\nInputs:")
    spo2_note = f" (from {adm_spo2_source})" if adm_spo2_source else ""
    fio2_note = f" (from {adm_fio2_source})" if adm_fio2_source else ""
    print(f"  SpO2:             {spo2:.0f}%{spo2_note}")
    print(f"  FiO2:             {fio2:.2f} ({fio2*100:.0f}%){fio2_note}")
    print(f"  Respiratory Rate: {resp_rate} breaths/min{vitals_source}")

    # Warn if FiO2 may be from post-intubation/ventilator settings
    if adm_fio2_source and "POST-INTUBATION" in adm_fio2_source:
        print(f"\nWARNING: FiO2 appears to be from post-intubation/ventilator settings, not the HFNC period.")
        print(f"  The ROX Index should ideally use the FiO2 the patient was on DURING HFNC.")
        print(f"  If the HFNC-period FiO2 is known, re-run with --fio2 <value> to override.")

    # Calculate ROX Index
    result = calculate_rox_index(spo2, fio2, resp_rate)

    # Display results
    print(f"\n{'─' * 60}")
    print(f"ROX Index: {result['rox_index']}")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Interpretation: {result['interpretation']}")
    print(f"{'─' * 60}")

    # Clinical reminder
    print(f"\nIMPORTANT: Never delay intubation when clinical signs indicate")
    print(f"impending respiratory decompensation, regardless of the numerical score.")
    print(f"Always integrate ROX trends with work of breathing, mental status,")
    print(f"vital signs, and pertinent laboratory data.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate ROX Index for Intubation after HFNC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    parser.add_argument(
        "--fio2",
        type=float,
        default=None,
        help="Override FiO2 value (decimal, e.g. 0.70). Use when EHR FiO2 is from post-intubation settings."
    )
    parser.add_argument(
        "--spo2",
        type=float,
        default=None,
        help="Override SpO2 value (%%). Use when EHR SpO2 is not from the HFNC period."
    )
    parser.add_argument(
        "--rr",
        type=int,
        default=None,
        help="Override respiratory rate (breaths/min). Use when EHR RR is not from the HFNC period."
    )
    args = parser.parse_args()
    main(args.patient_id, fio2_override=args.fio2, spo2_override=args.spo2, rr_override=args.rr)