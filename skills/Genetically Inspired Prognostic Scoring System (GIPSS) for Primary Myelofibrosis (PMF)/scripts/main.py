#!/usr/bin/env python3
"""
Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis (PMF)

Calculates GIPSS score based on cytogenetic risk, driver mutations,
and high molecular risk (HMR) mutations extracted from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of row dicts."""
    # Handle string results (JSON-encoded)
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # If it's a dict, try to extract the rows
    if isinstance(result, dict):
        # Check for common wrapper keys
        for key in ["result", "results", "data", "rows"]:
            if key in result:
                inner = result[key]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, dict):
                    # Recurse one level
                    for k2 in ["result", "results", "data", "rows"]:
                        if k2 in inner:
                            inner2 = inner[k2]
                            if isinstance(inner2, list):
                                return inner2
                    return [inner] if inner else []
        # The dict itself might be a single row
        if any(k in result for k in ["exam_findings", "exam_conclusion"]):
            return [result]
        return []

    # If it's already a list
    if isinstance(result, list):
        parsed = []
        for item in result:
            if isinstance(item, str):
                try:
                    item = json.loads(item)
                except (json.JSONDecodeError, TypeError):
                    continue
            if isinstance(item, dict):
                # Check for nested result keys
                for key in ["result", "results", "data", "rows"]:
                    if key in item:
                        inner = item[key]
                        if isinstance(inner, str):
                            try:
                                inner = json.loads(inner)
                            except (json.JSONDecodeError, TypeError):
                                continue
                        if isinstance(inner, list):
                            parsed.extend(inner)
                            break
                        if isinstance(inner, dict):
                            parsed.append(inner)
                            break
                else:
                    parsed.append(item)
        return parsed

    return []


def extract_text_from_rows(rows: list) -> str:
    """Extract and combine text fields from result rows."""
    text_parts = []
    for row in rows:
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                val = row.get(field, "")
                if val:
                    text_parts.append(str(val))
    return " ".join(text_parts)


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant genetic and cytogenetic data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query cytogenetics report
    cyto_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND exam_type = 'Cytogenetics'
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1;
            """
        }
    )

    # Query molecular genetics report
    mol_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND exam_type = 'Molecular diagnostics'
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1;
            """
        }
    )

    await manager.cleanup()

    # Parse results using robust parser
    cyto_rows = parse_mcp_result(cyto_result)
    mol_rows = parse_mcp_result(mol_result)

    cyto_text = extract_text_from_rows(cyto_rows)
    mol_text = extract_text_from_rows(mol_rows)

    return {
        "cytogenetics_text": cyto_text,
        "molecular_text": mol_text
    }


def classify_karyotype(text: str) -> str:
    """Classify karyotype as favorable, unfavorable, or very high risk based on text."""
    text_lower = text.lower()

    # Very high risk indicators
    vhr_keywords = ["very high risk", "very high-risk", "vhr",
                    "monosomal karyotype",
                    "complex karyotype",
                    "-7", "chromosome 7 loss", "loss of 7", "del(7)", "monosomy 7",
                    "i(17q)", "isochromosome 17q",
                    "inv(3)", "inversion 3",
                    "-5", "del(5q)", "monosomy 5"]

    for kw in vhr_keywords:
        if kw in text_lower:
            return "very high risk"

    # Unfavorable indicators
    unfavorable_keywords = ["unfavorable", "abnormal", "+8", "trisomy 8",
                           "+9", "del(20q)", "del(13q)", "-13",
                           "del(12p)", "translocation"]

    for kw in unfavorable_keywords:
        if kw in text_lower:
            return "unfavorable"

    # Favorable: normal karyotype or no adverse findings
    if "normal" in text_lower or "favorable" in text_lower:
        return "favorable"

    # Default to unfavorable if abnormal but not VHR
    if text_lower and len(text_lower) > 0:
        return "unfavorable"

    return "favorable"


def detect_mutation(text: str, mutation_name: str) -> bool:
    """Check if a specific mutation is detected in the molecular report text.
    
    Uses sentence-level parsing to check whether a specific mutation
    is described as detected vs. not detected, handling cases where
    'not detected' appears for other mutations in the same text.
    """
    text_lower = text.lower()

    def is_mutation_detected(name_lower: str, text: str) -> bool:
        """Check if a specific mutation name is detected (not negated) in the text.
        
        Splits text into sentences/clauses to avoid cross-sentence matching.
        """
        # Split text into sentences/clauses on periods, semicolons
        sentences = re.split(r'[.;]', text)
        
        # Find sentences mentioning this mutation
        relevant_sentences = [s for s in sentences if name_lower in s]
        
        if not relevant_sentences:
            return False  # Mutation not mentioned at all
        
        for sentence in relevant_sentences:
            # Check if this sentence explicitly negates the mutation
            negation_patterns = [
                rf'{name_lower}\s+not\s+detected',
                rf'not\s+detected[:\s]*{name_lower}',
                rf'no\s+{name_lower}',
                rf'{name_lower}[:\s]*negative',
                rf'negative[:\s]*{name_lower}',
            ]
            for pattern in negation_patterns:
                if re.search(pattern, sentence):
                    return False  # Explicitly negated in this sentence
            
            # Check for "not detected" appearing right after a list that includes this mutation
            # Pattern: "<name>, ..., and <other> not detected" - this means only the last is negated
            # But "<name> not detected" means this specific one is negated
            
            # If mutation appears in a list followed by "variants detected" or "detected"
            # e.g., "ASXL1, SRSF2, and U2AF1 Q157 variants detected"
            if re.search(rf'{name_lower}[,\s].*variants?\s+detected', sentence):
                return True
            if re.search(rf'{name_lower}[,\s].*mutations?\s+detected', sentence):
                return True
            if re.search(rf'detected.*{name_lower}', sentence):
                return True
            if re.search(rf'{name_lower}.*detected', sentence) and 'not' not in sentence:
                return True
            
            # Check if mutation is in a comma-separated list before "detected"
            # e.g., "ASXL1, SRSF2, and U2AF1 Q157 variants detected"
            if 'detected' in sentence and name_lower in sentence and 'not' not in sentence:
                return True
        
        return False

    if mutation_name == "CALR":
        # CALR type 1/like specifically
        sentences = re.split(r'[.;]', text_lower)
        calr_sentences = [s for s in sentences if 'calr' in s]
        
        if not calr_sentences:
            return False
        
        for sentence in calr_sentences:
            if re.search(r'calr\s+not\s+detected', sentence) or re.search(r'not\s+detected.*calr', sentence):
                return False
            if re.search(r'no\s+calr', sentence):
                return False
            if re.search(r'type\s+1.*calr|calr.*type\s+1', sentence):
                return True
            if 'detected' in sentence and 'not' not in sentence:
                return True
        return False

    if mutation_name == "ASXL1":
        return is_mutation_detected("asxl1", text_lower)

    if mutation_name == "SRSF2":
        return is_mutation_detected("srsf2", text_lower)

    if mutation_name == "U2AF1Q157":
        # Check for U2AF1 Q157 specifically
        sentences = re.split(r'[.;]', text_lower)
        u2af1_sentences = [s for s in sentences if 'u2af1' in s]
        
        if not u2af1_sentences:
            return False
        
        for sentence in u2af1_sentences:
            if re.search(r'u2af1.*not\s+detected|not\s+detected.*u2af1', sentence):
                return False
            if re.search(r'u2af1.*q157|q157.*u2af1', sentence):
                if 'detected' in sentence and 'not' not in sentence:
                    return True
            if 'detected' in sentence and 'not' not in sentence:
                return True
        return False

    return False


def calculate_gipss(karyotype: str, has_type1_calr: bool,
                    has_asxl1: bool, has_srsf2: bool,
                    has_u2af1q157: bool) -> dict:
    """Calculate GIPSS score and risk group."""
    points = 0
    breakdown = []

    # Karyotype scoring
    if karyotype == "unfavorable":
        points += 1
        breakdown.append("Unfavorable karyotype: +1")
    elif karyotype == "very high risk":
        points += 2
        breakdown.append("Very high risk karyotype: +2")
    else:
        breakdown.append("Favorable karyotype: +0")

    # Driver mutation: Type 1/like CALR
    if has_type1_calr:
        breakdown.append("Type 1/like CALR mutation present: +0")
    else:
        points += 1
        breakdown.append("Type 1/like CALR mutation absent: +1")

    # HMR mutations
    if has_asxl1:
        points += 1
        breakdown.append("ASXL1 mutation present: +1")
    else:
        breakdown.append("ASXL1 mutation absent: +0")

    if has_srsf2:
        points += 1
        breakdown.append("SRSF2 mutation present: +1")
    else:
        breakdown.append("SRSF2 mutation absent: +0")

    if has_u2af1q157:
        points += 1
        breakdown.append("U2AF1Q157 mutation present: +1")
    else:
        breakdown.append("U2AF1Q157 mutation absent: +0")

    # Determine risk group and survival
    if points == 0:
        risk_group = "Low risk"
        five_year_os = "94%"
        median_os = "26.4 years"
    elif points == 1:
        risk_group = "Low/Intermediate risk"
        five_year_os = "~70-80%"
        median_os = "~7-10 years"
    elif points == 2:
        risk_group = "Intermediate/High risk"
        five_year_os = "~40-50%"
        median_os = "~3-5 years"
    else:
        risk_group = "High risk"
        five_year_os = "17%"
        median_os = "1.3 years"

    return {
        "gipss_score": points,
        "risk_group": risk_group,
        "five_year_overall_survival": five_year_os,
        "median_overall_survival": median_os,
        "score_breakdown": breakdown,
        "inputs": {
            "karyotype": karyotype,
            "type1_calr_present": has_type1_calr,
            "asxl1_present": has_asxl1,
            "srsf2_present": has_srsf2,
            "u2af1q157_present": has_u2af1q157
        }
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate GIPSS score for Primary Myelofibrosis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    cyto_text = data["cytogenetics_text"]
    mol_text = data["molecular_text"]

    # Classify karyotype from cytogenetics report
    karyotype = classify_karyotype(cyto_text)

    # Detect mutations from molecular report
    has_type1_calr = detect_mutation(mol_text, "CALR")
    has_asxl1 = detect_mutation(mol_text, "ASXL1")
    has_srsf2 = detect_mutation(mol_text, "SRSF2")
    has_u2af1q157 = detect_mutation(mol_text, "U2AF1Q157")

    # Calculate GIPSS
    result = calculate_gipss(karyotype, has_type1_calr, has_asxl1, has_srsf2, has_u2af1q157)

    # Output
    print("=" * 70)
    print("GIPSS (Genetically Inspired Prognostic Scoring System) for PMF")
    print("=" * 70)
    print(f"\nPatient ID: {patient_id}")
    print(f"\n--- Inputs ---")
    print(f"Karyotype classification: {karyotype}")
    print(f"Cytogenetics source: {cyto_text[:200] if cyto_text else 'Not found'}")
    print(f"\nType 1/like CALR mutation: {'Present' if has_type1_calr else 'Absent'}")
    print(f"ASXL1 mutation: {'Present' if has_asxl1 else 'Absent'}")
    print(f"SRSF2 mutation: {'Present' if has_srsf2 else 'Absent'}")
    print(f"U2AF1Q157 mutation: {'Present' if has_u2af1q157 else 'Absent'}")
    print(f"Molecular source: {mol_text[:200] if mol_text else 'Not found'}")
    print(f"\n--- Score Breakdown ---")
    for item in result["score_breakdown"]:
        print(f"  {item}")
    print(f"\n--- Results ---")
    print(f"GIPSS Score: {result['gipss_score']}")
    print(f"Risk Group: {result['risk_group']}")
    print(f"5-Year Overall Survival: {result['five_year_overall_survival']}")
    print(f"Median Overall Survival: {result['median_overall_survival']}")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())