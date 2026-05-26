#!/usr/bin/env python3
"""
4Ts Score for Heparin-Induced Thrombocytopenia (HIT) Calculator

Calculates the pretest probability of HIT based on:
1. Thrombocytopenia - degree of platelet fall and nadir
2. Timing - onset of platelet fall relative to heparin exposure
3. Thrombosis - NEW thrombosis or other sequelae after heparin start
4. oTher causes - alternative explanations for thrombocytopenia
"""

import argparse
import asyncio
import json
import os
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                return json.loads(inner)
            if isinstance(inner, list):
                return inner
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            return json.loads(inner)
        if isinstance(inner, list):
            return inner
    return parsed if isinstance(parsed, list) else []


def parse_datetime(val):
    """Parse a datetime value from string or return as-is."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00").replace("+00:00", ""))
        except (ValueError, TypeError):
            return None
    return None


def score_thrombocytopenia(peak_plt: float, nadir_plt: float) -> dict:
    """
    Score the Thrombocytopenia component (0-2 points).

    2 pts: Platelet fall >50% AND nadir >= 20 x 10^9/L
    1 pt: Platelet fall 30-50%, OR nadir 10-19, OR fall >50% but nadir <20
    0 pts: Platelet fall <30%, OR nadir <10
    """
    if peak_plt <= 0:
        return {"score": 0, "rationale": "Invalid peak platelet value", "pct_fall": 0}

    pct_fall = ((peak_plt - nadir_plt) / peak_plt) * 100

    if pct_fall > 50 and nadir_plt >= 20:
        score = 2
        rationale = (
            f"Platelet count fell from peak {peak_plt:.0f} to nadir {nadir_plt:.0f} "
            f"({pct_fall:.1f}% decrease) with nadir >=20 x 10^9/L — classic HIT pattern"
        )
    elif pct_fall > 50 and nadir_plt < 20:
        score = 1
        rationale = (
            f"Platelet count fell from peak {peak_plt:.0f} to nadir {nadir_plt:.0f} "
            f"({pct_fall:.1f}% decrease) but nadir <20 — less specific for HIT"
        )
    elif 30 <= pct_fall <= 50:
        score = 1
        rationale = (
            f"Platelet count fell from peak {peak_plt:.0f} to nadir {nadir_plt:.0f} "
            f"({pct_fall:.1f}% decrease, 30-50% range) — moderate fall"
        )
    else:
        score = 0
        rationale = (
            f"Platelet count fell from peak {peak_plt:.0f} to nadir {nadir_plt:.0f} "
            f"({pct_fall:.1f}% decrease, <30%) — insufficient fall for HIT"
        )

    return {"score": score, "rationale": rationale, "pct_fall": round(pct_fall, 1)}


def score_timing_from_days(days_on_heparin: int,
                           prior_heparin_within_30d: bool = False,
                           prior_heparin_30_100d: bool = False) -> dict:
    """
    Score the Timing component (0-2 points) directly from days on heparin.

    Day 1 = first day of heparin exposure.
    2 pts: Clear onset days 5-10, OR <=1 day with prior heparin within 30 days
    1 pt: Consistent with 5-10 but not clear, OR >day 10, OR <=1 day with prior heparin 30-100d
    0 pts: Platelet fall <=4 days without prior heparin
    """
    if prior_heparin_within_30d and days_on_heparin <= 1:
        score = 2
        rationale = (
            f"Platelet fall on day {days_on_heparin} with prior heparin within 30 days — "
            f"rapid-onset HIT"
        )
    elif prior_heparin_30_100d and days_on_heparin <= 1:
        score = 1
        rationale = (
            f"Platelet fall on day {days_on_heparin} with prior heparin 30-100 days ago"
        )
    elif 5 <= days_on_heparin <= 10:
        score = 2
        rationale = (
            f"Platelet fall detected on day {days_on_heparin} of heparin — "
            f"within the classic 5-10 day typical onset window for HIT"
        )
    elif days_on_heparin > 10:
        score = 1
        rationale = (
            f"Platelet fall detected on day {days_on_heparin} — "
            f"after the typical 5-10 day window but late-onset HIT is possible"
        )
    elif days_on_heparin <= 4:
        score = 0
        rationale = (
            f"Platelet fall detected on day {days_on_heparin} — "
            f"too early for immune-mediated HIT without recent prior heparin exposure"
        )
    else:
        score = 1
        rationale = (
            f"Platelet fall timing (day {days_on_heparin}) is consistent but not definitive "
            f"for the 5-10 day window"
        )

    return {"score": score, "rationale": rationale, "days_on_heparin": days_on_heparin}


def score_thrombosis(diagnoses: list, heparin_start: datetime = None,
                     initial_heparin_was_prophylactic: bool = False) -> dict:
    """
    Score the Thrombosis component (0-2 points).

    CRITICAL: Only NEW thrombosis AFTER heparin start counts.
    Thrombosis that was the INDICATION for heparin (diagnosed at/before heparin start,
    or within 48 hours of THERAPEUTIC heparin start) should NOT be scored as a HIT-related event,
    since HIT-related thrombosis requires days for antibody formation.

    IMPORTANT: When initial heparin was PROPHYLACTIC (not started for an existing clot),
    any thrombosis that develops after heparin start is a NEW event — it was not the
    indication for heparin. The grace period only applies when heparin was started as
    TREATMENT for a known thrombosis.

    2 pts: Confirmed new thrombosis, skin necrosis, or acute systemic reaction after IV bolus
    1 pt: Progressive, recurrent, or suspected thrombosis; erythematous skin lesions
    0 pts: None
    """
    thrombosis_keywords = ["thrombosis", "embol", "dvt", "deep vein",
                           "pulmonary embolism", "arterial thromb", "skin necrosis"]

    # Grace period: thrombosis diagnosed within 48h of THERAPEUTIC heparin start
    # is considered the indication for heparin, not a new HIT-related event.
    # This does NOT apply when heparin was started as prophylaxis.
    INDICATION_GRACE_HOURS = 48

    confirmed_new_thrombosis = []
    suspected_new_thrombosis = []
    preexisting_thrombosis = []  # indication for heparin
    skin_reactions = []

    for diag in diagnoses:
        name = diag.get("diagnosis_name", "")
        name_lower = name.lower()
        dx_time = parse_datetime(diag.get("diagnosis_time"))

        # Check for skin necrosis
        if "skin necrosis" in name_lower or "heparin necrosis" in name_lower:
            if dx_time and heparin_start and dx_time >= heparin_start:
                skin_reactions.append(name)
            continue

        # Check for thrombosis/embolism
        is_thrombotic = any(kw in name_lower for kw in thrombosis_keywords)
        if not is_thrombotic:
            continue

        # Check if suspected vs confirmed
        is_suspected = ("suspected" in name_lower or "possible" in name_lower
                        or "probable" in name_lower or "rule out" in name_lower
                        or "r/o" in name_lower)
        is_progressive = "progressive" in name_lower or "recurrent" in name_lower

        # Determine timing relative to heparin start
        if dx_time and heparin_start:
            hours_after_heparin = (dx_time - heparin_start).total_seconds() / 3600

            if dx_time <= heparin_start:
                # Diagnosed at or before heparin start — clearly pre-existing
                preexisting_thrombosis.append(name)
            elif not initial_heparin_was_prophylactic and hours_after_heparin <= INDICATION_GRACE_HOURS:
                # Diagnosed within 48h of THERAPEUTIC heparin start — almost certainly
                # the indication for heparin, not a new HIT-related thrombosis
                preexisting_thrombosis.append(name)
            else:
                # Either: (a) heparin was prophylactic so any clot after start is new,
                # or (b) diagnosed >48h after therapeutic heparin start — could be HIT-related
                if is_suspected or is_progressive:
                    suspected_new_thrombosis.append(name)
                else:
                    confirmed_new_thrombosis.append(name)
        else:
            # Cannot determine timing — classify by suspicion level
            if is_suspected:
                suspected_new_thrombosis.append(name)
            elif is_progressive:
                suspected_new_thrombosis.append(name)
            else:
                # Cannot confirm timing, treat as suspected for safety
                suspected_new_thrombosis.append(name)

    # Score
    if confirmed_new_thrombosis or skin_reactions:
        score = 2
        items = confirmed_new_thrombosis + skin_reactions
        rationale = (
            f"New confirmed thrombosis/HIT sequelae AFTER heparin start: "
            f"{'; '.join(items)}. "
            f"Pre-existing thrombosis (indication for heparin): "
            f"{'; '.join(preexisting_thrombosis) if preexisting_thrombosis else 'None'}"
        )
    elif suspected_new_thrombosis:
        score = 1
        rationale = (
            f"Suspected or progressive thrombosis after heparin start: "
            f"{'; '.join(suspected_new_thrombosis)}. "
            f"Pre-existing thrombosis (indication for heparin): "
            f"{'; '.join(preexisting_thrombosis) if preexisting_thrombosis else 'None'}"
        )
    else:
        score = 0
        if preexisting_thrombosis:
            rationale = (
                f"No NEW thrombosis after heparin start. "
                f"Pre-existing thrombosis was the indication for anticoagulation: "
                f"{'; '.join(preexisting_thrombosis)}"
            )
        else:
            rationale = "No evidence of thrombosis or other HIT sequelae"

    return {
        "score": score,
        "rationale": rationale,
        "confirmed_new_thrombosis": confirmed_new_thrombosis,
        "suspected_new_thrombosis": suspected_new_thrombosis,
        "preexisting_thrombosis": preexisting_thrombosis
    }


def score_other_causes(diagnoses: list, admission_data: dict, lab_data: dict = None) -> dict:
    """
    Score the oTher causes component (0-2 points).

    2 pts: No other cause apparent
    1 pt: Possible other cause
    0 pts: Definite other cause present (sepsis with DIC, chemotherapy within 20 days,
           severe liver disease, etc.)
    """
    definite_causes = []
    possible_causes = []

    dx_names = [d.get("diagnosis_name", "") for d in diagnoses]
    combined_text = " ".join(dx_names).lower()

    past_history = (admission_data.get("past_medical_history", "") or "").lower()
    present_illness = (admission_data.get("present_illness", "") or "").lower()

    # Check for definite alternative causes
    # DIC is a definite cause
    if any("disseminated intravascular" in d.lower() or d.lower() == "dic" or "overt dic" in d.lower() for d in dx_names):
        definite_causes.append("Disseminated intravascular coagulation (DIC)")

    # Sepsis is a definite cause (especially with DIC)
    if "sepsis" in combined_text or "septic" in combined_text:
        definite_causes.append("Sepsis")

    # Chemotherapy within 20 days is a definite cause
    if "chemotherapy" in past_history or "chemotherapy" in present_illness or "chemo" in combined_text:
        definite_causes.append("Active chemotherapy")

    # Active malignancy with possible bone marrow involvement is a possible cause
    if any("metastatic" in d.lower() or "adenocarcinoma" in d.lower() or "cancer" in d.lower() for d in dx_names):
        possible_causes.append("Active malignancy (may cause platelet consumption/bone marrow involvement)")

    # Severe liver disease
    if "liver failure" in combined_text or "hepatic failure" in combined_text:
        definite_causes.append("Severe liver disease")

    # Post-surgical (within 3 days)
    if "post-surgical" in combined_text or "post operative" in combined_text:
        definite_causes.append("Recent surgery")

    # Additional possible causes
    if "drug-induced" in combined_text:
        possible_causes.append("Drug-induced thrombocytopenia")
    if "immune thrombocytopenia" in combined_text or "itp" in combined_text:
        possible_causes.append("Immune thrombocytopenia")
    if "liver disease" in combined_text and "liver failure" not in combined_text:
        possible_causes.append("Liver disease")
    if "renal" in combined_text or "kidney disease" in combined_text:
        possible_causes.append("Renal disease")

    # Use lab data to check for DIC criteria
    if lab_data:
        fibrinogen = lab_data.get("fibrinogen")
        inr = lab_data.get("inr")
        d_dimer = lab_data.get("d_dimer")
        if fibrinogen and fibrinogen < 150 and inr and inr > 1.5:
            if "Disseminated intravascular coagulation (DIC)" not in definite_causes:
                definite_causes.append(f"Lab findings consistent with DIC (fibrinogen={fibrinogen}, INR={inr})")

    # Determine score
    if definite_causes:
        score = 0
        all_causes = definite_causes + possible_causes
        rationale = (
            f"Definite alternative cause(s) for thrombocytopenia present: "
            f"{'; '.join(all_causes)}"
        )
    elif possible_causes:
        score = 1
        rationale = (
            f"Possible alternative cause(s) for thrombocytopenia: "
            f"{'; '.join(possible_causes)}"
        )
    else:
        score = 2
        rationale = "No apparent alternative explanation for thrombocytopenia"

    return {
        "score": score,
        "rationale": rationale,
        "definite_causes": definite_causes,
        "possible_causes": possible_causes
    }


def get_probability(total_score: int) -> dict:
    """Determine HIT probability category from total score."""
    if total_score >= 6:
        return {
            "category": "High",
            "risk_range": "40-80%",
            "recommendation": (
                "High probability of HIT. Stop all heparin products immediately. "
                "Start alternative anticoagulant (e.g., argatroban, fondaparinux). "
                "Send HIT antibody testing (anti-PF4/heparin ELISA + serotonin release assay)."
            )
        }
    elif total_score >= 4:
        return {
            "category": "Intermediate",
            "risk_range": "10-20%",
            "recommendation": (
                "Intermediate probability of HIT. Consider stopping heparin and starting "
                "alternative anticoagulant while awaiting HIT antibody test results. "
                "Send anti-PF4/heparin ELISA; if positive, confirm with functional assay (SRA)."
            )
        }
    else:
        return {
            "category": "Low",
            "risk_range": "0-5%",
            "recommendation": (
                "Low probability of HIT. HIT unlikely; consider alternative diagnoses. "
                "May continue heparin with close monitoring while investigating other causes. "
                "HIT antibody testing may not be necessary."
            )
        }


async def calculate_4ts(patient_id: str, clinical_peak_platelet: float = None,
                        heparin_days: int = None) -> dict:
    """Calculate the 4Ts Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Query platelet counts
        plt_query = f"""
        SELECT test_item_name, test_result, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%PLT%')
        ORDER BY report_time
        """
        plt_results = await execute_sql(manager, plt_query)

        if not plt_results or len(plt_results) < 1:
            return {"error": "No platelet count data found in database"}

        # Parse platelet values
        platelet_values = []
        for r in plt_results:
            try:
                val = float(r["test_result"])
                t = parse_datetime(r["report_time"])
                platelet_values.append({"value": val, "time": t})
            except (ValueError, TypeError):
                continue

        if len(platelet_values) < 1:
            return {"error": "Could not parse any platelet values"}

        # Determine peak and nadir platelet
        if len(platelet_values) == 1 and clinical_peak_platelet is not None:
            peak_plt = clinical_peak_platelet
            peak_source = "clinical_override"
            db_peak_plt = platelet_values[0]["value"]
            peak_entry = platelet_values[0]
            nadir_plt = platelet_values[0]["value"]
            nadir_entry = platelet_values[0]
        elif len(platelet_values) >= 2:
            db_peak_plt = max(p["value"] for p in platelet_values)
            if clinical_peak_platelet is not None and clinical_peak_platelet > db_peak_plt:
                peak_plt = clinical_peak_platelet
                peak_source = "clinical_override"
            else:
                peak_plt = db_peak_plt
                peak_source = "database"
            peak_entry = max(platelet_values, key=lambda x: x["value"])
            nadir_plt = min(p["value"] for p in platelet_values)
            nadir_entry = min(platelet_values, key=lambda x: x["value"])
        else:
            return {"error": "Insufficient platelet data: need at least 2 DB records or clinical_peak_platelet override"}

        # 2. Determine heparin exposure and timing
        heparin_query = f"""
        SELECT order_name, order_begin_time, order_end_time, order_state_name,
               frequency, once_dose
        FROM order_inpatient
        WHERE patient_id = '{patient_id}'
          AND (order_name ILIKE '%heparin%' OR order_name ILIKE '%肝素%'
               OR order_name ILIKE '%enoxaparin%' OR order_name ILIKE '%LMWH%'
               OR order_name ILIKE '%低分子%')
        ORDER BY order_begin_time
        """
        heparin_results = await execute_sql(manager, heparin_query)

        if not heparin_results:
            return {"error": "No heparin exposure found — 4Ts Score not applicable"}

        # Determine days on heparin
        heparin_start = parse_datetime(heparin_results[0]["order_begin_time"])
        days_on_heparin = None
        heparin_start_source = "order_begin_time"

        if heparin_start and heparin_days is None:
            # Calculate from timestamps
            fall_detected = nadir_entry.get("time") or datetime.now()
            days_on_heparin = (fall_detected.date() - heparin_start.date()).days + 1
        elif heparin_days is not None:
            # Use clinical override
            days_on_heparin = heparin_days
            heparin_start_source = "clinical_override_days"
        else:
            # Try admission time as proxy for heparin start
            visit_query = f"""
            SELECT admission_time FROM admission_record
            WHERE patient_id = '{patient_id}' LIMIT 1
            """
            visit_results = await execute_sql(manager, visit_query)
            if visit_results and visit_results[0].get("admission_time"):
                adm_time = parse_datetime(visit_results[0]["admission_time"])
                if adm_time:
                    fall_detected = nadir_entry.get("time") or datetime.now()
                    days_on_heparin = (fall_detected.date() - adm_time.date()).days + 1
                    heparin_start_source = "admission_time_proxy"

            if days_on_heparin is None:
                visit_query2 = f"""
                SELECT admission_time FROM visit_inpatient
                WHERE patient_id = '{patient_id}' LIMIT 1
                """
                visit_results2 = await execute_sql(manager, visit_query2)
                if visit_results2 and visit_results2[0].get("admission_time"):
                    adm_time2 = parse_datetime(visit_results2[0]["admission_time"])
                    if adm_time2:
                        fall_detected = nadir_entry.get("time") or datetime.now()
                        days_on_heparin = (fall_detected.date() - adm_time2.date()).days + 1
                        heparin_start_source = "visit_admission_time_proxy"

            if days_on_heparin is None:
                return {"error": "Could not determine heparin start date. Use --heparin_days to specify days on heparin."}

        # 3. Query all diagnoses
        diag_query = f"""
        SELECT diagnosis_name, diagnosis_class_name, diagnosis_time
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        ORDER BY diagnosis_time
        """
        diag_results = await execute_sql(manager, diag_query)

        # 4. Query admission data
        adm_query = f"""
        SELECT chief_complaints, present_illness, past_medical_history
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 1
        """
        adm_results = await execute_sql(manager, adm_query)
        admission_data = adm_results[0] if adm_results else {}

        # 5. Query additional lab data for DIC assessment
        lab_query = f"""
        SELECT test_item_name, test_result
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%fibrinogen%' OR test_item_name ILIKE '%INR%'
               OR test_item_name ILIKE '%D-Dimer%' OR test_item_name ILIKE '%d-dimer%')
        """
        lab_results = await execute_sql(manager, lab_query)
        lab_data = {}
        for lr in lab_results:
            name = lr.get("test_item_name", "").lower()
            try:
                val = float(lr["test_result"])
                if "fibrinogen" in name:
                    lab_data["fibrinogen"] = val
                elif "inr" in name:
                    lab_data["inr"] = val
                elif "d-dimer" in name or "dimer" in name:
                    lab_data["d_dimer"] = val
            except (ValueError, TypeError):
                continue

        # ===== Calculate 4Ts Components =====

        # 1. Thrombocytopenia
        thrombocytopenia = score_thrombocytopenia(peak_plt, nadir_plt)

        # 2. Timing
        timing = score_timing_from_days(days_on_heparin,
                                        prior_heparin_within_30d=False,
                                        prior_heparin_30_100d=False)

        # Determine if initial heparin was prophylactic (not started for existing clot)
        # Prophylactic indicators: frequency q8h/q12h/qd with subcutaneous dosing,
        # or low-dose UFH (typically 5000 U q8h/q12h)
        initial_heparin_was_prophylactic = False
        if heparin_results:
            first_order = heparin_results[0]
            first_name = (first_order.get("order_name", "") or "").lower()
            first_freq = (first_order.get("frequency", "") or "").lower()
            first_dose = first_order.get("once_dose")
            # Detect prophylactic heparin: low-dose UFH (5000 U or less) with intermittent frequency
            if first_freq in ["q8h", "q12h", "bid", "tid", "qd", "q.d.", "daily"]:
                if first_dose is not None and first_dose <= 5000:
                    initial_heparin_was_prophylactic = True
                elif "prophylaxis" in first_name or "prophylactic" in first_name:
                    initial_heparin_was_prophylactic = True
            elif "prophylaxis" in first_name or "prophylactic" in first_name:
                initial_heparin_was_prophylactic = True

        # 3. Thrombosis — pass heparin_start and prophylactic flag so the function
        #    can distinguish indication-for-heparin thrombosis from new HIT-related thrombosis
        thrombosis = score_thrombosis(diag_results, heparin_start=heparin_start,
                                     initial_heparin_was_prophylactic=initial_heparin_was_prophylactic)

        # 4. Other causes
        other = score_other_causes(diag_results, admission_data, lab_data)

        # Total score
        total = thrombocytopenia["score"] + timing["score"] + thrombosis["score"] + other["score"]
        probability = get_probability(total)

        return {
            "patient_id": patient_id,
            "platelet_data": {
                "peak_platelet": peak_plt,
                "peak_source": peak_source,
                "db_peak_platelet": db_peak_plt if len(platelet_values) >= 1 else None,
                "nadir_platelet": nadir_plt,
                "percent_fall": thrombocytopenia["pct_fall"]
            },
            "heparin_data": {
                "first_heparin_start": str(heparin_start) if heparin_start else None,
                "heparin_orders": len(heparin_results),
                "heparin_medications": [h.get("order_name", "") for h in heparin_results],
                "days_on_heparin": days_on_heparin,
                "days_source": heparin_start_source,
                "initial_heparin_was_prophylactic": initial_heparin_was_prophylactic,
                "prior_heparin_exposure": False
            },
            "component_scores": {
                "thrombocytopenia": thrombocytopenia,
                "timing": timing,
                "thrombosis": thrombosis,
                "other_causes": other
            },
            "total_score": total,
            "probability": probability
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="4Ts Score for HIT Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR")
    parser.add_argument("--clinical_peak_platelet", type=float, default=None,
                        help="Override peak platelet from clinical data (if known to differ from database)")
    parser.add_argument("--heparin_days", type=int, default=None,
                        help="Number of days patient has been on heparin (used when order timestamps are unavailable)")
    args = parser.parse_args()

    result = asyncio.run(calculate_4ts(args.patient_id, args.clinical_peak_platelet, args.heparin_days))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
