#!/usr/bin/env python3
"""
Drug Resistance in Pneumonia (DRIP) Score Calculator

Predicts risk for community-acquired pneumonia due to drug-resistant pathogens (CAP-DRP).

Reference:
- Webb BJ, et al. Derivation and Multicenter Validation of the Drug Resistance
  in Pneumonia Score. Antimicrobial Agents and Chemotherapy. 2016;60(4):2652-2663.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission_record for past_medical_history, personal_history, document_content
    sql_admission = f"""
    SELECT past_medical_history, personal_history, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY create_time DESC
    LIMIT 1;
    """
    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query order_inpatient for PPI/H2 blocker and antibiotic orders
    sql_orders = f"""
    SELECT order_name, order_class, order_type, drug_flag, order_begin_time, order_end_time,
           order_state_name, order_advice, specification, frequency
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY submit_time DESC;
    """
    result_orders = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_orders}
    )

    # Query diagnostic_record for prior diagnoses
    sql_diagnoses = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC;
    """
    result_diagnoses = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diagnoses}
    )

    await manager.cleanup()

    # Parse results - handle various MCP return formats
    def parse_mcp_result(result):
        """Parse MCP query result, handling different possible formats."""
        if result is None:
            return []
        parsed = None
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
            except json.JSONDecodeError:
                return []
        else:
            parsed = result
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, list):
                    return inner
                return [inner] if inner else []
            return parsed
        if isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    try:
                        inner_parsed = json.loads(inner)
                        return inner_parsed if isinstance(inner_parsed, list) else [inner_parsed]
                    except json.JSONDecodeError:
                        return []
                return inner if isinstance(inner, list) else [inner]
            return [parsed]
        return []

    admission_data = parse_mcp_result(result_admission)
    orders_data = parse_mcp_result(result_orders)
    diagnoses_data = parse_mcp_result(result_diagnoses)

    return {
        "admission": admission_data,
        "orders": orders_data,
        "diagnoses": diagnoses_data
    }


def extract_drip_risk_factors(data: dict) -> dict:
    """
    Extract DRIP score risk factors from patient EHR data.

    DRIP Score Components:
    Major Risk Factors (2 points each):
      1. Antibiotic use within 60 days
      2. Long-term care resident
      3. Tube feeding (NG, nasojejunal, PEG)
      4. Prior drug-resistant pneumonia diagnosis within 1 year

    Minor Risk Factors (1 point each):
      5. Hospitalization within 60 days
      6. Chronic pulmonary disease
      7. Poor functional status (Karnofsky <70 or non-ambulatory)
      8. H2 blocker or PPI within 14 days
      9. Active wound care at time of admission
      10. MRSA colonization within 1 year
    """
    risk_factors = {
        # Major (2 points each)
        "antibiotic_use_60_days": False,
        "long_term_care_resident": False,
        "tube_feeding": False,
        "prior_drug_resistant_pneumonia_1_year": False,
        # Minor (1 point each)
        "hospitalization_60_days": False,
        "chronic_pulmonary_disease": False,
        "poor_functional_status": False,
        "h2_blocker_or_ppi": False,
        "active_wound_care": False,
        "mrsa_colonization_1_year": False,
    }

    # Combine text fields for keyword searching
    text_fields = []
    for record in data.get("admission", []):
        for field in ["past_medical_history", "personal_history", "document_content"]:
            val = record.get(field, "") or ""
            text_fields.append(val)
    combined_text = " ".join(text_fields).lower()

    # --- Major Risk Factors ---

    # 1. Antibiotic use within 60 days
    recent_antibiotic_patterns = [
        r"antibiotics?\s+(within|in\s+the\s+past|recent|prior)\s+\d+\s+day",
        r"recent\s+antibiotic",
        r"antibiotic[^.]*within\s+60\s+days",
        r"antibiotic[^.]*within\s+the\s+past\s+month",
    ]
    no_antibiotic_patterns = ["no recent antibiotics", "no recent antibiotic", "no antibiotic",
                              "no antibiotics", "denies antibiotic"]
    has_no_antibiotic = any(pat in combined_text for pat in no_antibiotic_patterns)
    if not has_no_antibiotic:
        for pat in recent_antibiotic_patterns:
            if re.search(pat, combined_text):
                risk_factors["antibiotic_use_60_days"] = True
                break

    # 2. Long-term care resident (NOT assisted living or group home)
    ltc_keywords = ["long-term care", "long term care", "ltc", "nursing home", "skilled nursing",
                    "snf", "rehabilitation facility", "extended care"]
    ltc_exclude = ["assisted living", "group home"]
    no_ltc_patterns = ["not a nursing home resident", "not a nursing home", "no nursing home",
                       "not in a nursing home", "not a long-term care", "not a long term care",
                       "not in long-term care", "not in long term care",
                       "not a resident of", "not a ltc resident", "lives independently",
                       "lives at home", "independent functional status"]
    has_no_ltc = any(pat in combined_text for pat in no_ltc_patterns)
    if not has_no_ltc:
        if any(kw in combined_text for kw in ltc_keywords):
            if not any(kw in combined_text for kw in ltc_exclude):
                risk_factors["long_term_care_resident"] = True

    # 3. Tube feeding (NG, nasojejunal, PEG)
    tube_keywords = ["tube feeding", "tube feed", "ng tube", "nasogastric tube", "nasojejunal",
                     "peg tube", "percutaneous endoscopic gastrostomy", "enteral feeding",
                     "g-tube", "gastrostomy tube"]
    no_tube_keywords = ["no tube feeds", "no tube feeding", "no tube feed"]
    has_no_tube = any(kw in combined_text for kw in no_tube_keywords)
    if not has_no_tube:
        if any(kw in combined_text for kw in tube_keywords):
            risk_factors["tube_feeding"] = True

    # 4. Prior drug-resistant pneumonia within 1 year
    drp_keywords = ["drug-resistant pneumonia", "drug resistant pneumonia", "drp",
                    "mdr pneumonia", "multidrug-resistant pneumonia", "vre pneumonia",
                    "pseudomonas pneumonia", "mrsa pneumonia", "esbl pneumonia"]
    no_drp_keywords = ["no prior drug-resistant pneumonia", "no prior drug resistant pneumonia",
                       "no drug-resistant pneumonia", "no drug resistant pneumonia",
                       "no history of drug-resistant pneumonia", "denies drug-resistant pneumonia",
                       "no known drug-resistant pneumonia", "no drp"]
    has_no_drp = any(kw in combined_text for kw in no_drp_keywords)
    if not has_no_drp:
        if any(kw in combined_text for kw in drp_keywords):
            risk_factors["prior_drug_resistant_pneumonia_1_year"] = True

    # --- Minor Risk Factors ---

    # 5. Hospitalization within 60 days
    hosp_keywords = ["hospitalization within", "hospitalized within", "admitted within",
                     "recent hospitalization", "recent admission", "prior hospitalization"]
    no_hosp_keywords = ["no recent hospitalization", "no recent hospitalisation",
                        "no recent admission", "no hospitalization", "no hospitalisation"]
    has_no_hosp = any(kw in combined_text for kw in no_hosp_keywords)
    if not has_no_hosp:
        for pat in hosp_keywords:
            if pat in combined_text:
                risk_factors["hospitalization_60_days"] = True
                break

    # 6. Chronic pulmonary disease
    cpd_keywords = ["copd", "chronic obstructive pulmonary disease", "chronic lung disease",
                    "emphysema", "chronic bronchitis", "bronchiectasis", "interstitial lung disease",
                    "pulmonary fibrosis", "cystic fibrosis", "chronic respiratory failure"]
    no_cpd_keywords = ["no chronic pulmonary", "no chronic lung", "no known chronic lung",
                       "no known chronic pulmonary", "no copd", "no pulmonary disease",
                       "no chronic respiratory", "no known copd",
                       "no known chf, copd", "no known.*copd", "no known.*chronic pulmonary",
                       "no known.*chronic lung"]
    has_no_cpd = any(kw in combined_text for kw in no_cpd_keywords)
    # Also use regex for comma-separated negation lists (e.g., "No known CHF, COPD, CKD")
    if not has_no_cpd:
        negation_list_patterns = [
            r"no\s+known\s+[a-z,\s]*copd",
            r"no\s+known\s+[a-z,\s]*chronic\s+pulmonary",
            r"no\s+known\s+[a-z,\s]*chronic\s+lung",
            r"no\s+known\s+[a-z,\s]*emphysema",
            r"no\s+known\s+[a-z,\s]*bronchiectasis",
        ]
        for pat in negation_list_patterns:
            if re.search(pat, combined_text):
                has_no_cpd = True
                break
    if not has_no_cpd:
        if any(kw in combined_text for kw in cpd_keywords):
            risk_factors["chronic_pulmonary_disease"] = True

    # Also check diagnostic records for chronic pulmonary disease
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(kw in diag_name for kw in cpd_keywords):
            risk_factors["chronic_pulmonary_disease"] = True

    # 7. Poor functional status (Karnofsky <70 or non-ambulatory)
    poor_func_keywords = ["non-ambulatory", "nonambulatory", "bedbound", "bedridden",
                         "wheelchair bound", "karnofsky", "poor functional status",
                         "dependent in adl", "fully dependent", "limited mobility"]
    good_func_keywords = ["independent in activities of daily living", "independent in adl",
                         "lives independently", "ambulatory", "fully independent",
                         "independent in activities"]
    has_good_func = any(kw in combined_text for kw in good_func_keywords)
    if not has_good_func:
        if any(kw in combined_text for kw in poor_func_keywords):
            risk_factors["poor_functional_status"] = True
    else:
        # Check for Karnofsky <70 specifically
        karnofsky_match = re.search(r"karnofsky[^0-9]*(\d+)", combined_text)
        if karnofsky_match and int(karnofsky_match.group(1)) < 70:
            risk_factors["poor_functional_status"] = True

    # 8. H2 blocker or PPI within 14 days
    ppi_keywords = ["omeprazole", "pantoprazole", "esomeprazole", "lansoprazole",
                   "rabeprazole", "dexlansoprazole", "prilosec", "protonix", "nexium",
                   "prevacid", "aciphex", "proton pump inhibitor", "ppi"]
    h2_keywords = ["famotidine", "ranitidine", "cimetidine", "nizatidine",
                  "pepcid", "zantac", "tagamet", "h2 blocker", "h2 receptor antagonist",
                  "h2ra"]
    acid_keywords = ppi_keywords + h2_keywords

    # Negation patterns for H2 blocker/PPI
    no_ppi_keywords = ["no h2 blocker", "no h2-blocker", "no ppi", "no proton pump",
                       "no recent h2 blocker", "no recent ppi", "no recent proton pump",
                       "no h2 blocker/ppi", "no h2 blocker or ppi", "no ppi/h2",
                       "no h2ra", "denies ppi", "denies h2 blocker",
                       "no recent h2 blocker/ppi use",
                       "not on h2 blocker", "not on ppi", "not on h2-blocker",
                       "not on proton pump", "not on h2 blocker or ppi",
                       "not on ppi/h2", "not on h2ra"]
    has_no_ppi = any(kw in combined_text for kw in no_ppi_keywords)
    if not has_no_ppi:
        # Check text fields
        for kw in acid_keywords:
            if kw in combined_text:
                risk_factors["h2_blocker_or_ppi"] = True
                break

        # Also check inpatient orders
        for order in data.get("orders", []):
            order_name = (order.get("order_name", "") or "").lower()
            order_advice = (order.get("order_advice", "") or "").lower()
            specification = (order.get("specification", "") or "").lower()
            combined_order = f"{order_name} {order_advice} {specification}"
            for kw in acid_keywords:
                if kw in combined_order:
                    risk_factors["h2_blocker_or_ppi"] = True
                    break

    # 9. Active wound care at time of admission
    wound_keywords = ["wound care", "wound dressing", "wound vac", "negative pressure wound",
                     "pressure ulcer", "decubitus ulcer", "wound dehiscence", "surgical wound",
                     "chronic wound", "open wound"]
    no_wound_keywords = ["no wound care", "no active wound", "no wound dressing",
                        "no wound vac", "no pressure ulcer", "no decubitus",
                        "no wound", "denies wound"]
    has_no_wound = any(kw in combined_text for kw in no_wound_keywords)
    if not has_no_wound:
        if any(kw in combined_text for kw in wound_keywords):
            risk_factors["active_wound_care"] = True

    # 10. MRSA colonization within 1 year
    mrsa_keywords = ["mrsa colonization", "mrsa colonisation", "mrsa positive",
                    "mrsa-positive", "mrsa carrier", "methicillin-resistant staphylococcus aureus colonization"]
    no_mrsa_keywords = ["no known mrsa", "no mrsa colonization", "no mrsa colonisation",
                       "no mrsa"]
    has_no_mrsa = any(kw in combined_text for kw in no_mrsa_keywords)
    if not has_no_mrsa:
        if any(kw in combined_text for kw in mrsa_keywords):
            risk_factors["mrsa_colonization_1_year"] = True

    return risk_factors


def calculate_drip_score(risk_factors: dict) -> dict:
    """
    Calculate the DRIP score from extracted risk factors.

    Major Risk Factors (2 points each):
      1. Antibiotic use within 60 days
      2. Long-term care resident
      3. Tube feeding
      4. Prior drug-resistant pneumonia within 1 year

    Minor Risk Factors (1 point each):
      5. Hospitalization within 60 days
      6. Chronic pulmonary disease
      7. Poor functional status
      8. H2 blocker or PPI within 14 days
      9. Active wound care at admission
      10. MRSA colonization within 1 year
    """
    major_points = 0
    major_details = []

    if risk_factors["antibiotic_use_60_days"]:
        major_points += 2
        major_details.append("Antibiotic use within 60 days (+2)")
    if risk_factors["long_term_care_resident"]:
        major_points += 2
        major_details.append("Long-term care resident (+2)")
    if risk_factors["tube_feeding"]:
        major_points += 2
        major_details.append("Tube feeding (+2)")
    if risk_factors["prior_drug_resistant_pneumonia_1_year"]:
        major_points += 2
        major_details.append("Prior drug-resistant pneumonia within 1 year (+2)")

    minor_points = 0
    minor_details = []

    if risk_factors["hospitalization_60_days"]:
        minor_points += 1
        minor_details.append("Hospitalization within 60 days (+1)")
    if risk_factors["chronic_pulmonary_disease"]:
        minor_points += 1
        minor_details.append("Chronic pulmonary disease (+1)")
    if risk_factors["poor_functional_status"]:
        minor_points += 1
        minor_details.append("Poor functional status (+1)")
    if risk_factors["h2_blocker_or_ppi"]:
        minor_points += 1
        minor_details.append("H2 blocker or PPI within 14 days (+1)")
    if risk_factors["active_wound_care"]:
        minor_points += 1
        minor_details.append("Active wound care at admission (+1)")
    if risk_factors["mrsa_colonization_1_year"]:
        minor_points += 1
        minor_details.append("MRSA colonization within 1 year (+1)")

    total_score = major_points + minor_points

    if total_score < 4:
        risk_category = "Low risk"
        management = "Consider treating without extended-spectrum antibiotics."
    else:
        risk_category = "High risk"
        management = "Broad-spectrum antibiotic coverage is more likely required."

    return {
        "total_score": total_score,
        "major_points": major_points,
        "minor_points": minor_points,
        "major_details": major_details,
        "minor_details": minor_details,
        "risk_category": risk_category,
        "management": management,
        "risk_factors": risk_factors
    }


async def main_async(patient_id: str):
    """Main async function to compute DRIP score for a patient."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Extract DRIP risk factors
    risk_factors = extract_drip_risk_factors(data)

    # Calculate DRIP score
    result = calculate_drip_score(risk_factors)

    # Output results
    print("=" * 60)
    print("DRUG RESISTANCE IN PNEUMONIA (DRIP) SCORE")
    print("=" * 60)
    print()
    print("MAJOR RISK FACTORS (2 points each):")
    if result["major_details"]:
        for detail in result["major_details"]:
            print(f"  \u2713 {detail}")
    else:
        print("  (none)")
    print(f"  Major subtotal: {result['major_points']} points")
    print()
    print("MINOR RISK FACTORS (1 point each):")
    if result["minor_details"]:
        for detail in result["minor_details"]:
            print(f"  \u2713 {detail}")
    else:
        print("  (none)")
    print(f"  Minor subtotal: {result['minor_points']} points")
    print()
    print("-" * 60)
    print(f"TOTAL DRIP SCORE: {result['total_score']}")
    print(f"RISK CATEGORY: {result['risk_category']}")
    print(f"MANAGEMENT: {result['management']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Drug Resistance in Pneumonia (DRIP) Score Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for DRIP score calculation"
    )
    args = parser.parse_args()
    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
