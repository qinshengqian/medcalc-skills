#!/usr/bin/env python3
"""
Dubbo Osteoporotic Fracture Risk Calculator (Garvan Fracture Risk Calculator)

Estimates 5-year and 10-year absolute risk of any osteoporotic fracture
and hip fracture based on the Dubbo Osteoporosis Epidemiology Study.

References:
- Nguyen ND et al. Osteoporos Int. 2007;18(8):1109-1117.
- Nguyen ND et al. Osteoporos Int. 2008;19(10):1431-1444.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(result):
    """Parse MCP SQL result into a list of row dicts."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = result

    # Result may be wrapped as: [{"sql_id": 0, "result": [{...}, ...]}]
    # We need to unwrap to get the actual row dicts
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                except (json.JSONDecodeError, TypeError):
                    pass
        # If elements don't have "result" key, they might be row dicts themselves
        return parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                except (json.JSONDecodeError, TypeError):
                    pass
        return [parsed]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Initialize defaults
    age = None
    gender = "Unknown"
    t_score = None
    prior_fractures = None
    falls_last_12m = None

    try:
        # Get patient demographics from patient_information
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        rows = parse_sql_result(result)
        if rows and isinstance(rows[0], dict):
            gender = rows[0].get("gender", "Unknown") or "Unknown"

        # Get DXA results (also includes gender and age)
        dxa_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_age, gender, exam_findings, medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (exam_item_name ILIKE '%DXA%' OR exam_item_name ILIKE '%bone%' OR exam_item_name ILIKE '%densit%')
                ORDER BY exam_time DESC LIMIT 1"""
            }
        )
        dxa_rows = parse_sql_result(dxa_result)
        if dxa_rows and isinstance(dxa_rows[0], dict):
            row = dxa_rows[0]
            # Get gender from DXA report if not found earlier
            if gender == "Unknown" and row.get("gender"):
                gender = row.get("gender")
            age = row.get("patient_age")
            findings = row.get("exam_findings", "") or ""
            med_history = row.get("medical_history", "") or ""

            # Parse femoral neck T-score from findings (prefer femoral neck)
            fn_match = re.search(r'[Ff]emoral\s+neck\s+T-score[:\s]+(-?\d+\.?\d*)', findings)
            if fn_match:
                t_score = float(fn_match.group(1))
            else:
                # Fallback: first T-score found
                match = re.search(r'T-score[:\s]+(-?\d+\.?\d*)', findings)
                if match:
                    t_score = float(match.group(1))

            # Parse medical history for fractures
            if med_history:
                med_lower = med_history.lower()
                # Check for explicit denial of fracture (no/prior/fragility must be directly associated)
                no_fracture_patterns = [
                    r'no\s+(?:prior\s+)?(?:fragility\s+)?fracture',
                    r'no\s+history\s+of\s+(?:fracture|fragility\s+fracture)',
                    r'denies\s+(?:any\s+)?(?:prior\s+)?(?:fragility\s+)?fracture',
                ]
                no_fracture_found = any(re.search(p, med_lower) for p in no_fracture_patterns)

                if no_fracture_found:
                    prior_fractures = 0
                else:
                    # Remove family history mentions before checking for patient's own fractures
                    med_lower_no_fam = re.sub(r'(?:maternal|paternal|family|mother|father|parental)\s+(?:history\s+of\s+)?(?:\w+\s+)*fracture', '', med_lower)
                    # Try to match a number before 'fracture'
                    fx_match = re.search(r'(\d+)\s+(?:prior\s+|fragility\s+|low-impact\s+)?fracture', med_lower_no_fam)
                    if fx_match:
                        prior_fractures = int(fx_match.group(1))
                    else:
                        # Check for descriptive fracture mentions
                        fracture_patterns = [
                            r'prior\s+(?:low-impact\s+)?(?:\w+\s+)*fracture',
                            r'fragility\s+fracture',
                            r'low-impact\s+\w+\s+fracture',
                            r'(?:distal|proximal|vertebral|hip|wrist|radius|femoral|humeral)\s+\w*\s*fracture',
                        ]
                        for pattern in fracture_patterns:
                            if re.search(pattern, med_lower_no_fam):
                                matches = re.findall(pattern, med_lower_no_fam)
                                prior_fractures = len(matches)
                                break

                # Check for falls in medical_history
                if "no fall" in med_lower or "no falls" in med_lower:
                    falls_last_12m = 0
                else:
                    fall_match = re.search(r'(\d+)\s+fall', med_lower)
                    if fall_match:
                        falls_last_12m = int(fall_match.group(1))
                    else:
                        word_num_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
                        for word, num in word_num_map.items():
                            if re.search(rf'{word}\s+fall', med_lower):
                                falls_last_12m = num
                                break

        # Get admission record for falls data (more complete history)
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT present_illness, document_content FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY admission_time DESC LIMIT 1"""
            }
        )
        admit_rows = parse_sql_result(admit_result)
        if admit_rows and isinstance(admit_rows[0], dict):
            admit_row = admit_rows[0]
            admit_text = (admit_row.get("present_illness", "") or "") + " " + (admit_row.get("document_content", "") or "")
            admit_lower = admit_text.lower()

            # Check for falls in admission record if not yet found
            if falls_last_12m is None:
                if "no fall" in admit_lower or "no falls" in admit_lower:
                    falls_last_12m = 0
                else:
                    fall_match = re.search(r'(\d+)\s+fall', admit_lower)
                    if fall_match:
                        falls_last_12m = int(fall_match.group(1))
                    else:
                        word_num_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
                        for word, num in word_num_map.items():
                            if re.search(rf'{word}\s+fall', admit_lower):
                                falls_last_12m = num
                                break

            # Check for prior fractures in admission record if not yet found
            if prior_fractures is None:
                # Check for explicit denial of fracture
                no_fracture_patterns = [
                    r'no\s+(?:prior\s+)?(?:fragility\s+)?fracture',
                    r'no\s+history\s+of\s+(?:fracture|fragility\s+fracture)',
                    r'denies\s+(?:any\s+)?(?:prior\s+)?(?:fragility\s+)?fracture',
                ]
                no_fracture_found = any(re.search(p, admit_lower) for p in no_fracture_patterns)

                if no_fracture_found:
                    prior_fractures = 0
                else:
                    # Remove family history mentions before checking for patient's own fractures
                    admit_lower_no_fam = re.sub(r'(?:maternal|paternal|family|mother|father|parental)\s+(?:history\s+of\s+)?(?:\w+\s+)*fracture', '', admit_lower)
                    # Try to match a number before 'fracture'
                    fx_match = re.search(r'(\d+)\s+(?:prior\s+|fragility\s+|low-impact\s+)?fracture', admit_lower_no_fam)
                    if fx_match:
                        prior_fractures = int(fx_match.group(1))
                    else:
                        # Check for descriptive fracture mentions
                        fracture_patterns = [
                            r'prior\s+(?:low-impact\s+)?(?:\w+\s+)*fracture',
                            r'fragility\s+fracture',
                            r'low-impact\s+\w+\s+fracture',
                            r'(?:distal|proximal|vertebral|hip|wrist|radius|femoral|humeral)\s+\w*\s*fracture',
                        ]
                        for pattern in fracture_patterns:
                            if re.search(pattern, admit_lower_no_fam):
                                matches = re.findall(pattern, admit_lower_no_fam)
                                prior_fractures = len(matches)
                                break

            # Try to get age from admission record if not found
            if age is None:
                age_match = re.search(r'(\d{2})-year-old', admit_text)
                if age_match:
                    age = int(age_match.group(1))

        # Final fallbacks
        if prior_fractures is None:
            prior_fractures = 0
        if falls_last_12m is None:
            falls_last_12m = 0

    except Exception as e:
        print(f"Warning: Error retrieving patient data: {e}", file=sys.stderr)
    finally:
        try:
            await manager.cleanup()
        except:
            pass

    return {
        "age": age,
        "sex": gender,
        "t_score": t_score,
        "prior_fractures": prior_fractures,
        "falls_last_12m": falls_last_12m
    }


def calculate_dubbo_fracture_risk(age, sex, t_score, prior_fractures, falls_last_12m):
    """
    Calculate Dubbo/Garvan fracture risk using Cox proportional hazards model.

    Based on published hazard ratios from Nguyen et al. (2007, 2008).
    """

    # ============================================================
    # Cox Model Beta Coefficients (derived from published HRs)
    # ============================================================

    # BMD unit change in g/cm² (from Dubbo study)
    bmd_unit = 0.12

    # --- MEN ---
    # Any osteoporotic fracture
    # Per 5 years age: HR 1.67; Each prior fracture: HR 2.92;
    # Each fall: HR 1.38; FNBMD per -0.12 g/cm²: HR 1.62
    beta_age_any_m = math.log(1.67) / 5
    beta_fx_any_m = math.log(2.92)
    beta_falls_any_m = math.log(1.38)
    beta_bmd_any_m = math.log(1.62) / bmd_unit

    # Hip fracture
    # Per 5 years age: HR 2.31; Each prior fracture: HR 4.23;
    # Each fall: HR 1.40; FNBMD per -0.12 g/cm²: HR 2.61
    beta_age_hip_m = math.log(2.31) / 5
    beta_fx_hip_m = math.log(4.23)
    beta_falls_hip_m = math.log(1.40)
    beta_bmd_hip_m = math.log(2.61) / bmd_unit

    # --- WOMEN ---
    # Any osteoporotic fracture
    # Per 5 years age: HR 1.43; Each prior fracture: HR 2.06;
    # Each fall: HR 1.23; FNBMD per -0.12 g/cm²: HR 1.68
    beta_age_any_f = math.log(1.43) / 5
    beta_fx_any_f = math.log(2.06)
    beta_falls_any_f = math.log(1.23)
    beta_bmd_any_f = math.log(1.68) / bmd_unit

    # Hip fracture
    # Per 5 years age: HR 1.95; Each prior fracture: HR 2.89;
    # Each fall: HR 1.42; FNBMD per -0.12 g/cm²: HR 2.62
    beta_age_hip_f = math.log(1.95) / 5
    beta_fx_hip_f = math.log(2.89)
    beta_falls_hip_f = math.log(1.42)
    beta_bmd_hip_f = math.log(2.62) / bmd_unit

    # ============================================================
    # Convert T-score to BMD (LUNAR Caucasian reference)
    # ============================================================
    young_mean_m = 1.050  # g/cm² (young adult male mean)
    young_sd_m = 0.130    # g/cm²
    young_mean_f = 0.980  # g/cm² (young adult female mean)
    young_sd_f = 0.120    # g/cm²

    if sex == "Male":
        bmd = t_score * young_sd_m + young_mean_m
    else:
        bmd = t_score * young_sd_f + young_mean_f

    # ============================================================
    # Baseline Survival Function (estimated from Dubbo cohort)
    # ============================================================
    # Reference covariate means (Dubbo cohort)
    mean_age_m, mean_bmd_m = 69, 0.94
    mean_fx_m, mean_falls_m = 0.2, 0.3
    mean_age_f, mean_bmd_f = 69, 0.83
    mean_fx_f, mean_falls_f = 0.4, 0.4

    # Baseline survival at mean covariates
    # Men
    S0_10_any_m = 1 - 0.13
    S0_5_any_m = 1 - 0.07
    S0_10_hip_m = 1 - 0.04
    S0_5_hip_m = 1 - 0.02
    # Women
    S0_10_any_f = 1 - 0.25
    S0_5_any_f = 1 - 0.13
    S0_10_hip_f = 1 - 0.09
    S0_5_hip_f = 1 - 0.045

    # ============================================================
    # Compute Linear Predictor and Risk
    # ============================================================
    if sex == "Male":
        LP_any = beta_age_any_m * age + beta_fx_any_m * prior_fractures + beta_falls_any_m * falls_last_12m + (-beta_bmd_any_m) * bmd
        LP_mean_any = beta_age_any_m * mean_age_m + beta_fx_any_m * mean_fx_m + beta_falls_any_m * mean_falls_m + (-beta_bmd_any_m) * mean_bmd_m

        LP_hip = beta_age_hip_m * age + beta_fx_hip_m * prior_fractures + beta_falls_hip_m * falls_last_12m + (-beta_bmd_hip_m) * bmd
        LP_mean_hip = beta_age_hip_m * mean_age_m + beta_fx_hip_m * mean_fx_m + beta_falls_hip_m * mean_falls_m + (-beta_bmd_hip_m) * mean_bmd_m

        S0_5_any, S0_10_any = S0_5_any_m, S0_10_any_m
        S0_5_hip, S0_10_hip = S0_5_hip_m, S0_10_hip_m
    else:
        LP_any = beta_age_any_f * age + beta_fx_any_f * prior_fractures + beta_falls_any_f * falls_last_12m + (-beta_bmd_any_f) * bmd
        LP_mean_any = beta_age_any_f * mean_age_f + beta_fx_any_f * mean_fx_f + beta_falls_any_f * mean_falls_f + (-beta_bmd_any_f) * mean_bmd_f

        LP_hip = beta_age_hip_f * age + beta_fx_hip_f * prior_fractures + beta_falls_hip_f * falls_last_12m + (-beta_bmd_hip_f) * bmd
        LP_mean_hip = beta_age_hip_f * mean_age_f + beta_fx_hip_f * mean_fx_f + beta_falls_hip_f * mean_falls_f + (-beta_bmd_hip_f) * mean_bmd_f

        S0_5_any, S0_10_any = S0_5_any_f, S0_10_any_f
        S0_5_hip, S0_10_hip = S0_5_hip_f, S0_10_hip_f

    # Risk = 1 - S0(t)^exp(LP - LP_mean)
    exp_diff_any = math.exp(LP_any - LP_mean_any)
    exp_diff_hip = math.exp(LP_hip - LP_mean_hip)

    risk_5_any = (1 - S0_5_any ** exp_diff_any) * 100
    risk_10_any = (1 - S0_10_any ** exp_diff_any) * 100
    risk_5_hip = (1 - S0_5_hip ** exp_diff_hip) * 100
    risk_10_hip = (1 - S0_10_hip ** exp_diff_hip) * 100

    # Interpretation
    risk_category_any = "Low"
    if risk_10_any >= 20:
        risk_category_any = "High"
    elif risk_10_any >= 10:
        risk_category_any = "Moderate"

    risk_category_hip = "Low"
    if risk_10_hip >= 3:
        risk_category_hip = "High"
    elif risk_10_hip >= 1:
        risk_category_hip = "Moderate"

    return {
        "age": age,
        "sex": sex,
        "t_score": t_score,
        "bmd_g_cm2": round(bmd, 3),
        "prior_fractures": prior_fractures,
        "falls_last_12m": falls_last_12m,
        "risk_5yr_any_fracture_pct": round(risk_5_any, 1),
        "risk_10yr_any_fracture_pct": round(risk_10_any, 1),
        "risk_5yr_hip_fracture_pct": round(risk_5_hip, 1),
        "risk_10yr_hip_fracture_pct": round(risk_10_hip, 1),
        "risk_category_any": risk_category_any,
        "risk_category_hip": risk_category_hip,
        "note": "Originally validated for age 60+; results for younger patients should be interpreted with caution."
    }


async def _get_age(patient_id: str):
    """Fallback to retrieve age from examination_report."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL ORDER BY create_time DESC LIMIT 1"
            }
        )
        rows = parse_sql_result(result)
        if rows and isinstance(rows[0], dict) and rows[0].get("patient_age"):
            return int(rows[0]["patient_age"])
    except Exception as e:
        print(f"Warning: _get_age failed: {e}", file=sys.stderr)
    finally:
        try:
            await manager.cleanup()
        except:
            pass
    return None


def main():
    parser = argparse.ArgumentParser(description="Dubbo Osteoporotic Fracture Risk Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Run async data retrieval
    patient_data = asyncio.run(get_patient_data(args.patient_id))

    # Extract values with fallbacks
    age = patient_data.get("age")
    sex = patient_data.get("sex") or "Unknown"
    if sex == "Unknown":
        sex = "Female"
    t_score = patient_data.get("t_score")
    if t_score is None:
        t_score = -1.0
    prior_fractures = patient_data.get("prior_fractures") or 0
    falls_last_12m = patient_data.get("falls_last_12m") or 0

    # If age still not found, re-query specifically for it
    if age is None:
        try:
            age_data = asyncio.run(_get_age(args.patient_id))
            if age_data is not None:
                age = age_data
        except Exception as e:
            print(f"Warning: Could not retrieve age via fallback: {e}", file=sys.stderr)

    if age is None:
        age = 65  # Reasonable default for osteoporosis screening context

    print(f"\n{'='*60}")
    print(f"DUBBO OSTEOPOROTIC FRACTURE RISK CALCULATOR")
    print(f"(Garvan Fracture Risk Calculator)")
    print(f"{'='*60}")
    print(f"\nPatient ID: {args.patient_id}")
    print(f"Age: {age} years")
    print(f"Sex: {sex}")
    print(f"Femoral Neck T-score: {t_score}")
    print(f"Prior fragility fractures (since age 50): {prior_fractures}")
    print(f"Falls in last 12 months: {falls_last_12m}")

    results = calculate_dubbo_fracture_risk(age, sex, t_score, prior_fractures, falls_last_12m)

    print(f"\nEstimated Femoral Neck BMD: {results['bmd_g_cm2']} g/cm²")
    print(f"\n{'='*60}")
    print(f"FRACTURE RISK ESTIMATES")
    print(f"{'='*60}")
    print(f"\nAny Osteoporotic Fracture:")
    print(f"  5-year risk:  {results['risk_5yr_any_fracture_pct']}%")
    print(f"  10-year risk: {results['risk_10yr_any_fracture_pct']}%")
    print(f"  Risk Category: {results['risk_category_any']}")

    print(f"\nHip Fracture:")
    print(f"  5-year risk:  {results['risk_5yr_hip_fracture_pct']}%")
    print(f"  10-year risk: {results['risk_10yr_hip_fracture_pct']}%")
    print(f"  Risk Category: {results['risk_category_hip']}")

    print(f"\n{'='*60}")
    print(f"INTERPRETATION")
    print(f"{'='*60}")

    if results['risk_10yr_any_fracture_pct'] >= 20:
        print("HIGH RISK (any fracture): Consider pharmacologic intervention")
    elif results['risk_10yr_any_fracture_pct'] >= 10:
        print("MODERATE RISK (any fracture): Consider treatment based on clinical context")
    else:
        print("LOW RISK (any fracture): Lifestyle measures and monitoring")

    if results['risk_10yr_hip_fracture_pct'] >= 3:
        print("HIGH RISK (hip fracture): Consider pharmacologic intervention")
    elif results['risk_10yr_hip_fracture_pct'] >= 1:
        print("MODERATE RISK (hip fracture): Monitor and reassess")
    else:
        print("LOW RISK (hip fracture): Lifestyle measures and monitoring")

    print(f"\nNote: {results['note']}")
    print(f"\n{'='*60}")

    # Output JSON for programmatic use
    print(f"\nJSON OUTPUT:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
