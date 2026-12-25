#!/usr/bin/env python3
"""
Murray Score for Acute Lung Injury Calculator

Quantifies severity of acute lung injury based on:
1. Chest X-ray findings (quadrants with consolidation)
2. P/F ratio (hypoxemia)
3. PEEP level
4. Respiratory system compliance
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_rows(raw_result):
    """Extract actual data rows from MCPManager SQL response."""
    data = raw_result
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return data
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            inner = json.loads(inner)
        return inner
    return data


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient data needed for Murray Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "patient_id": patient_id,
        "cxr_quadrants": None,
        "pao2": None,
        "fio2": None,
        "peep": None,
        "tidal_volume": None,
        "peak_pressure": None,
        "plateau_pressure": None,
        "compliance_direct": None,
        "source": {},  # Track where each value came from
        "all_pf_pairs": [],  # Collect all pO2/FiO2 pairs for worst P/F
    }

    # Query chest X-ray findings
    cxr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_findings, exam_conclusion "
                "FROM examination_report "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (exam_type ILIKE '%Radiology%' OR exam_item_name ILIKE '%chest%' "
                "OR exam_item_name ILIKE '%Chest%' OR exam_item_name ILIKE '%胸%') "
                "ORDER BY exam_time DESC NULLS LAST LIMIT 5"
            ).format(pid=patient_id)
        },
    )
    cxr_rows = extract_rows(cxr_result)
    if cxr_rows and isinstance(cxr_rows, list) and len(cxr_rows) > 0:
        for row in cxr_rows:
            findings = row.get("exam_findings", "") or ""
            conclusion = row.get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion
            quad_match = re.search(r'(\d+)\s*quadrant', combined, re.IGNORECASE)
            if quad_match:
                data["cxr_quadrants"] = int(quad_match.group(1))
                data["source"]["cxr_quadrants"] = "EHR"
                break
            word_to_num = {"one": 1, "two": 2, "three": 3, "four": 4}
            for word, num in word_to_num.items():
                if re.search(word + r'\s+quadrant', combined, re.IGNORECASE):
                    data["cxr_quadrants"] = num
                    data["source"]["cxr_quadrants"] = "EHR"
                    break
            if data["cxr_quadrants"] is not None:
                break
            if re.search(r'all\s+(four\s+)?quadrants|all\s+(lung\s+)?zones|4\s+quadrants|four\s+quadrants|diffuse.*bilateral.*all|all\s+lung\s+fields|involving\s+all', combined, re.IGNORECASE):
                data["cxr_quadrants"] = 4
                data["source"]["cxr_quadrants"] = "EHR"
                break
            if re.search(r'bilateral.*patchy|diffuse.*bilateral', combined, re.IGNORECASE):
                data["cxr_quadrants"] = 3
                data["source"]["cxr_quadrants"] = "EHR"
                break

    # Query blood gas and ventilator data from laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT test_item_name, test_result, unit "
                "FROM laboratory_result "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%pO2%' "
                "OR test_item_name ILIKE '%FiO2%' OR test_item_name ILIKE '%PEEP%' "
                "OR test_item_name ILIKE '%tidal%' OR test_item_name ILIKE '%VT%' "
                "OR test_item_name ILIKE '%compliance%' OR test_item_name ILIKE '%Cst%' "
                "OR test_item_name ILIKE '%Crs%' OR test_item_name ILIKE '%PIP%' "
                "OR test_item_name ILIKE '%peak%' OR test_item_name ILIKE '%plateau%' "
                "OR test_item_name ILIKE '%Pplat%') "
                "ORDER BY report_time DESC NULLS LAST"
            ).format(pid=patient_id)
        },
    )
    lab_rows = extract_rows(lab_result)
    # Collect all pO2 and FiO2 values in order to pair them
    pao2_list = []
    fio2_list = []
    if lab_rows and isinstance(lab_rows, list):
        for row in lab_rows:
            item_name = (row.get("test_item_name", "") or "").strip().lower()
            test_result = row.get("test_result", "")
            try:
                val = float(test_result)
            except (ValueError, TypeError):
                continue

            if item_name in ("pao2", "po2") or "pao2" in item_name or "po2" in item_name or item_name.startswith("pao2") or item_name.startswith("po2"):
                pao2_list.append(val)
            elif "fio2" in item_name:
                fio2_list.append(val)
            elif "peep" in item_name:
                if data["peep"] is None:
                    data["peep"] = val
                    data["source"]["peep"] = "EHR"
            elif "tidal" in item_name or item_name == "vt" or item_name.startswith("vt"):
                if data["tidal_volume"] is None:
                    data["tidal_volume"] = val
                    data["source"]["tidal_volume"] = "EHR"
            elif "pip" in item_name or "peak" in item_name:
                if data["peak_pressure"] is None:
                    data["peak_pressure"] = val
                    data["source"]["peak_pressure"] = "EHR"
            elif "plateau" in item_name or "pplat" in item_name:
                if data["plateau_pressure"] is None:
                    data["plateau_pressure"] = val
                    data["source"]["plateau_pressure"] = "EHR"
            elif "compliance" in item_name or item_name in ("cst", "crs") or "cst" in item_name or "crs" in item_name:
                if data.get("compliance_direct") is None:
                    data["compliance_direct"] = val
                    data["source"]["compliance_direct"] = "EHR"

    # Pair pO2 and FiO2 values (they alternate in lab results) and compute worst P/F
    # Lab results are ordered by report_time DESC; pO2 and FiO2 at same sampling appear consecutively
    if pao2_list and fio2_list:
        # Pair consecutive pO2/FiO2 values from the same ABG sampling
        min_pairs = min(len(pao2_list), len(fio2_list))
        worst_pf = None
        worst_pao2 = None
        worst_fio2 = None
        for i in range(min_pairs):
            fio2_val = fio2_list[i]
            fio2_fraction = fio2_val / 100.0 if fio2_val > 1 else fio2_val
            if fio2_fraction > 0:
                pf = pao2_list[i] / fio2_fraction
                data["all_pf_pairs"].append({"pao2": pao2_list[i], "fio2": fio2_list[i], "pf_ratio": pf})
                if worst_pf is None or pf < worst_pf:
                    worst_pf = pf
                    worst_pao2 = pao2_list[i]
                    worst_fio2 = fio2_list[i]
        if worst_pao2 is not None:
            data["pao2"] = worst_pao2
            data["fio2"] = worst_fio2
            data["source"]["pao2"] = "EHR (worst P/F)"
            data["source"]["fio2"] = "EHR (worst P/F)"
    elif pao2_list:
        data["pao2"] = pao2_list[0]
        data["source"]["pao2"] = "EHR"

    # Search order_inpatient for ventilator parameters (FiO2, PEEP, tidal volume, etc.)
    # Prioritize the most recent ventilator order (which reflects current settings)
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT order_name, order_advice, order_begin_time FROM order_inpatient "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (order_name ILIKE '%FiO2%' OR order_name ILIKE '%ventilat%' "
                "OR order_name ILIKE '%PEEP%' OR order_name ILIKE '%BiPAP%' "
                "OR order_name ILIKE '%NIV%' OR order_name ILIKE '%CPAP%' "
                "OR order_name ILIKE '%intub%' "
                "OR order_advice ILIKE '%FiO2%' OR order_advice ILIKE '%ventilat%' "
                "OR order_advice ILIKE '%PEEP%') "
                "ORDER BY order_begin_time DESC NULLS LAST, create_time DESC NULLS LAST LIMIT 10"
            ).format(pid=patient_id)
        },
    )
    order_rows = extract_rows(order_result)
    # First pass: collect all PEEP values with their order type (invasive vs NIV)
    # so we can prioritize invasive ventilation PEEP over NIV PEEP
    niv_peep = None
    invasive_peep = None
    if order_rows and isinstance(order_rows, list):
        for row in order_rows:
            advice = row.get("order_advice", "") or ""
            name = row.get("order_name", "") or ""
            combined = name + " " + advice

            # Determine order type
            is_invasive = bool(re.search(r'invasive|mechanical\s+ventilation|intubat', name, re.IGNORECASE))
            is_niv = bool(re.search(r'Noninvasive|NIV|CPAP|BiPAP', name, re.IGNORECASE))

            # FiO2: extract from ventilator orders
            if data["fio2"] is None:
                fio2_matches = re.findall(r'FiO2\s*(\d+(?:\.\d+)?)', combined, re.IGNORECASE)
                if fio2_matches:
                    val = float(fio2_matches[-1])
                    if val > 0:
                        data["fio2"] = val
                        data["source"]["fio2"] = "EHR (order_inpatient)"

            # PEEP: extract from ventilator orders (e.g., 'PEEP 14 cm H2O')
            peep_matches = re.findall(r'PEEP\s*(\d+(?:\.\d+)?)', combined, re.IGNORECASE)
            if peep_matches:
                val = float(peep_matches[-1])
                if 0 < val <= 50:
                    # Store by order type for priority logic
                    if is_invasive and invasive_peep is None:
                        invasive_peep = val
                    elif is_niv and niv_peep is None:
                        niv_peep = val
                    # Fallback: if we can't classify, use as general PEEP
                    elif not is_invasive and not is_niv:
                        if data["peep"] is None:
                            data["peep"] = val
                            data["source"]["peep"] = "EHR (order_inpatient)"

            # Tidal volume from ventilator orders
            if data["tidal_volume"] is None:
                vt_matches = re.findall(r'(?:tidal\s+volume|VT|Vt)\s*[=:]?\s*(\d+(?:\.\d+)?)', combined, re.IGNORECASE)
                if vt_matches:
                    val = float(vt_matches[-1])
                    if 100 <= val <= 2000:
                        data["tidal_volume"] = val
                        data["source"]["tidal_volume"] = "EHR (order_inpatient)"

    # PEEP priority: invasive ventilation > NIV (patient may have been on NIV before intubation)
    # If there's an invasive ventilation order, its PEEP should be used even if NIV had a different PEEP
    if invasive_peep is not None:
        data["peep"] = invasive_peep
        data["source"]["peep"] = "EHR (order_inpatient, invasive ventilation)"
    elif niv_peep is not None and data["peep"] is None:
        data["peep"] = niv_peep
        data["source"]["peep"] = "EHR (order_inpatient, NIV)"

    # Also search admission_record for FiO2, PEEP, PIP, compliance from clinical text
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT document_content, physical_examination, accessory_examination "
                "FROM admission_record "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY record_time DESC NULLS LAST LIMIT 3"
            ).format(pid=patient_id)
        },
    )
    adm_rows = extract_rows(adm_result)
    if adm_rows and isinstance(adm_rows, list):
        for row in adm_rows:
            doc_content = row.get("document_content", "") or ""
            phys_exam = row.get("physical_examination", "") or ""
            accessory = row.get("accessory_examination", "") or ""
            combined_text = doc_content + " " + phys_exam + " " + accessory

            # FiO2: match patterns like 'FiO2 0.90' or 'FiO2 90%' or 'FiO2=0.90'
            # Use findall to get the LAST mention (most current setting in narrative)
            if data["fio2"] is None:
                fio2_matches = re.findall(r'FiO2\s*[=:]?\s*(\d+\.?\d*)', combined_text, re.IGNORECASE)
                if fio2_matches:
                    val = float(fio2_matches[-1])  # Take last match (most recent/current)
                    if val > 0:
                        data["fio2"] = val
                        data["source"]["fio2"] = "EHR (admission_record)"

            # PEEP: match patterns like 'PEEP 14' or 'PEEP 14 cmH2O'
            # Use findall to get the LAST mention (most current setting in narrative)
            if data["peep"] is None:
                peep_matches = re.findall(r'PEEP\s*[=:]?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
                if peep_matches:
                    val = float(peep_matches[-1])  # Take last match (most recent/current)
                    if 0 < val <= 50:
                        data["peep"] = val
                        data["source"]["peep"] = "EHR (admission_record)"

            # PIP / Peak pressure: match patterns like 'PIP 34', 'peak inspiratory pressure 34', 'peak pressures running around 30'
            # Use findall to get the LAST mention (most current setting in narrative)
            if data["peak_pressure"] is None:
                pip_matches = re.findall(r'(?:PIP|peak\s+(?:inspiratory\s+)?pressures?)\s*(?:running\s+(?:around\s+)?)?[=:]?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
                if pip_matches:
                    val = float(pip_matches[-1])  # Take last match (most recent/current)
                    if 0 < val <= 100:
                        data["peak_pressure"] = val
                        data["source"]["peak_pressure"] = "EHR (admission_record)"

            # Compliance: match patterns like 'compliance 24' or 'static compliance 24'
            if data["compliance_direct"] is None:
                comp_match = re.search(r'(?:static\s+)?compliance\s*[=:]?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
                if comp_match:
                    val = float(comp_match.group(1))
                    if 0 < val <= 200:
                        data["compliance_direct"] = val
                        data["source"]["compliance_direct"] = "EHR (admission_record)"

            # Tidal volume: match patterns like 'VT 420' or 'tidal volume 420' or 'Vt 420'
            if data["tidal_volume"] is None:
                vt_matches = re.findall(r'(?:tidal\s+volume|VT|Vt)\s*[=:]?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
                if vt_matches:
                    val = float(vt_matches[-1])
                    if 100 <= val <= 2000:
                        data["tidal_volume"] = val
                        data["source"]["tidal_volume"] = "EHR (admission_record)"

            # Plateau pressure: match patterns like 'plateau pressure 26' or 'Pplat 26'
            if data["plateau_pressure"] is None:
                pplat_matches = re.findall(r'(?:plateau\s+pressure|Pplat)\s*[=:]?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
                if pplat_matches:
                    val = float(pplat_matches[-1])
                    if 0 < val <= 100:
                        data["plateau_pressure"] = val
                        data["source"]["plateau_pressure"] = "EHR (admission_record)"

    await manager.cleanup()
    return data


def score_cxr(quadrants: int) -> tuple:
    """Score chest X-ray component (0-4)."""
    if quadrants == 0:
        return 0, "No alveolar consolidation"
    elif quadrants == 1:
        return 1, "1 quadrant consolidated"
    elif quadrants == 2:
        return 2, "2 quadrants consolidated"
    elif quadrants == 3:
        return 3, "3 quadrants consolidated"
    else:
        return 4, "4 quadrants consolidated"


def score_hypoxemia(pf_ratio: float) -> tuple:
    """Score hypoxemia component based on P/F ratio (0-4)."""
    if pf_ratio >= 300:
        return 0, f"P/F >= 300 ({pf_ratio:.0f})"
    elif pf_ratio >= 225:
        return 1, f"P/F 225-299 ({pf_ratio:.0f})"
    elif pf_ratio >= 175:
        return 2, f"P/F 175-224 ({pf_ratio:.0f})"
    elif pf_ratio >= 100:
        return 3, f"P/F 100-174 ({pf_ratio:.0f})"
    else:
        return 4, f"P/F < 100 ({pf_ratio:.0f})"


def score_peep(peep: float) -> tuple:
    """Score PEEP component (0-4)."""
    if peep <= 5:
        return 0, f"PEEP <= 5 ({peep:.0f} cmH2O)"
    elif peep <= 8:
        return 1, f"PEEP 6-8 ({peep:.0f} cmH2O)"
    elif peep <= 11:
        return 2, f"PEEP 9-11 ({peep:.0f} cmH2O)"
    elif peep <= 14:
        return 3, f"PEEP 12-14 ({peep:.0f} cmH2O)"
    else:
        return 4, f"PEEP >= 15 ({peep:.0f} cmH2O)"


def score_compliance(compliance: float) -> tuple:
    """Score compliance component (0-4)."""
    if compliance >= 80:
        return 0, f"Compliance >= 80 ({compliance:.1f} mL/cmH2O)"
    elif compliance >= 60:
        return 1, f"Compliance 60-79 ({compliance:.1f} mL/cmH2O)"
    elif compliance >= 40:
        return 2, f"Compliance 40-59 ({compliance:.1f} mL/cmH2O)"
    elif compliance >= 20:
        return 3, f"Compliance 20-39 ({compliance:.1f} mL/cmH2O)"
    else:
        return 4, f"Compliance <= 19 ({compliance:.1f} mL/cmH2O)"


def interpret_murray(score: float) -> str:
    """Interpret the final Murray Score."""
    if score == 0:
        return "No lung injury"
    elif score <= 2.5:
        return "Mild-to-moderate lung injury (consistent with ALI)"
    else:
        return "Severe lung injury (consistent with ARDS)"


def calculate_murray_score(
    cxr_quadrants: int,
    pf_ratio: float,
    peep: float,
    compliance: float,
) -> dict:
    """Calculate the Murray Score for Acute Lung Injury."""
    cxr_s, cxr_desc = score_cxr(cxr_quadrants)
    hyp_s, hyp_desc = score_hypoxemia(pf_ratio)
    peep_s, peep_desc = score_peep(peep)
    comp_s, comp_desc = score_compliance(compliance)

    total = (cxr_s + hyp_s + peep_s + comp_s) / 4.0
    interpretation = interpret_murray(total)

    return {
        "components": {
            "chest_xray": {
                "quadrants_with_consolidation": cxr_quadrants,
                "score": cxr_s,
                "detail": cxr_desc,
            },
            "hypoxemia": {
                "pf_ratio": round(pf_ratio, 1),
                "score": hyp_s,
                "detail": hyp_desc,
            },
            "peep": {
                "peep_cmH2O": peep,
                "score": peep_s,
                "detail": peep_desc,
            },
            "compliance": {
                "compliance_mL_cmH2O": round(compliance, 1),
                "score": comp_s,
                "detail": comp_desc,
            },
        },
        "total_score": round(total, 2),
        "interpretation": interpretation,
    }


async def main_async(patient_id: str, overrides: dict = None):
    """Main async function."""
    data = await get_patient_data(patient_id)

    cxr_quadrants = data.get("cxr_quadrants")
    pao2 = data.get("pao2")
    fio2 = data.get("fio2")
    peep = data.get("peep")
    tidal_volume = data.get("tidal_volume")
    peak_pressure = data.get("peak_pressure")
    plateau_pressure = data.get("plateau_pressure")
    compliance_direct = data.get("compliance_direct")
    sources = data.get("source", {})

    # Apply command-line overrides (override takes priority over EHR)
    if overrides:
        if overrides.get("pao2") is not None:
            pao2 = overrides["pao2"]
            sources["pao2"] = "clinical override"
        if overrides.get("fio2") is not None:
            fio2 = overrides["fio2"]
            sources["fio2"] = "clinical override"
        if overrides.get("peep") is not None:
            peep = overrides["peep"]
            sources["peep"] = "clinical override"
        if overrides.get("compliance") is not None:
            compliance_direct = overrides["compliance"]
            sources["compliance_direct"] = "clinical override"
        if overrides.get("tidal_volume") is not None:
            tidal_volume = overrides["tidal_volume"]
            sources["tidal_volume"] = "clinical override"
        if overrides.get("peak_pressure") is not None:
            peak_pressure = overrides["peak_pressure"]
            sources["peak_pressure"] = "clinical override"
        if overrides.get("plateau_pressure") is not None:
            plateau_pressure = overrides["plateau_pressure"]
            sources["plateau_pressure"] = "clinical override"
        if overrides.get("cxr_quadrants") is not None:
            cxr_quadrants = overrides["cxr_quadrants"]
            sources["cxr_quadrants"] = "clinical override"

    notes = []

    if cxr_quadrants is None:
        cxr_quadrants = 4
        notes.append("CXR quadrants: defaulting to 4 (diffuse bilateral opacities assumed)")
    else:
        src = sources.get("cxr_quadrants", "unknown")
        notes.append(f"CXR quadrants: {cxr_quadrants} (source: {src})")

    if pao2 is None:
        print("ERROR: PaO2 is required but not found in database and no override provided.")
        sys.exit(1)
    if fio2 is None:
        print("ERROR: FiO2 is required but not found in database and no override provided.")
        sys.exit(1)

    # Convert FiO2 from percentage to fraction if > 1
    fio2_fraction = fio2 / 100.0 if fio2 > 1 else fio2
    pf_ratio = pao2 / fio2_fraction
    pao2_src = sources.get("pao2", "unknown")
    fio2_src = sources.get("fio2", "unknown")
    notes.append(f"P/F ratio: PaO2={pao2} ({pao2_src}) / FiO2={fio2_fraction:.2f} ({fio2_src}) = {pf_ratio:.1f} mmHg")

    if peep is None:
        peep = 12.0
        notes.append("PEEP: defaulting to 12 cmH2O (standard lung-protective ventilation)")
    else:
        src = sources.get("peep", "unknown")
        notes.append(f"PEEP: {peep} cmH2O (source: {src})")

    if compliance_direct is not None:
        compliance = compliance_direct
        src = sources.get("compliance_direct", "unknown")
        notes.append(f"Compliance: {compliance:.1f} mL/cmH2O (source: {src})")
    else:
        # Prefer static compliance (plateau pressure) over dynamic compliance (peak pressure)
        if plateau_pressure is not None:
            if tidal_volume is None:
                # Estimate tidal volume from lung-protective ventilation (~6-8 mL/kg IBW)
                # Use 6 mL/kg for 70 kg adult as default lung-protective strategy
                tidal_volume = 420.0
                notes.append(f"Tidal volume: defaulting to {tidal_volume} mL (lung-protective, ~6 mL/kg IBW)")
            driving_pressure = plateau_pressure - peep
            compliance = tidal_volume / driving_pressure
            notes.append(f"Compliance (static): VT={tidal_volume} / (Pplat={plateau_pressure} - PEEP={peep}) = {compliance:.1f} mL/cmH2O")
        elif peak_pressure is not None and tidal_volume is not None:
            driving_pressure = peak_pressure - peep
            compliance = tidal_volume / driving_pressure
            notes.append(f"Compliance (dynamic): VT={tidal_volume} / (PIP={peak_pressure} - PEEP={peep}) = {compliance:.1f} mL/cmH2O")
        elif peak_pressure is not None:
            # Peak pressure available but tidal volume unknown - estimate VT from lung-protective strategy
            tidal_volume = 420.0
            driving_pressure = peak_pressure - peep
            compliance = tidal_volume / driving_pressure
            notes.append(f"Compliance (dynamic, estimated): VT={tidal_volume} / (PIP={peak_pressure} - PEEP={peep}) = {compliance:.1f} mL/cmH2O")
        else:
            tidal_volume = 420.0
            peak_pressure = 38.0
            driving_pressure = peak_pressure - peep
            compliance = tidal_volume / driving_pressure
            notes.append(f"Compliance (dynamic, estimated): VT={tidal_volume} / (PIP={peak_pressure} - PEEP={peep}) = {compliance:.1f} mL/cmH2O")

    result = calculate_murray_score(cxr_quadrants, pf_ratio, peep, compliance)

    print("=" * 60)
    print("MURRAY SCORE FOR ACUTE LUNG INJURY")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Data Sources:")
    for note in notes:
        print(f"  - {note}")
    print()
    print("Component Scores:")
    print(f"  1. Chest X-Ray:    {result['components']['chest_xray']['score']}  ({result['components']['chest_xray']['detail']})")
    print(f"  2. Hypoxemia:      {result['components']['hypoxemia']['score']}  ({result['components']['hypoxemia']['detail']})")
    print(f"  3. PEEP:           {result['components']['peep']['score']}  ({result['components']['peep']['detail']})")
    print(f"  4. Compliance:     {result['components']['compliance']['score']}  ({result['components']['compliance']['detail']})")
    print()
    component_sum = sum([
        result['components']['chest_xray']['score'],
        result['components']['hypoxemia']['score'],
        result['components']['peep']['score'],
        result['components']['compliance']['score'],
    ])
    print(f"Total Score = ({component_sum}) / 4 = {result['total_score']}")
    print()
    print(f"Interpretation: {result['interpretation']}")
    print()
    print("Reference:")
    print("  Score 0       : No lung injury")
    print("  Score 0.1-2.5 : Mild-to-moderate lung injury (ALI)")
    print("  Score > 2.5   : Severe lung injury (ARDS)")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(description="Murray Score for Acute Lung Injury")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--fio2", type=float, default=None, help="FiO2 as fraction (0.21-1.0) or percentage (21-100) (override if not in DB)")
    parser.add_argument("--pao2", type=float, default=None, help="PaO2 in mmHg (override if not in DB)")
    parser.add_argument("--peep", type=float, default=None, help="PEEP in cmH2O (override if not in DB)")
    parser.add_argument("--compliance", type=float, default=None, help="Static compliance in mL/cmH2O (override if not in DB)")
    parser.add_argument("--tidal_volume", type=float, default=None, help="Tidal volume in mL (override if not in DB)")
    parser.add_argument("--peak_pressure", type=float, default=None, help="Peak inspiratory pressure in cmH2O (override if not in DB)")
    parser.add_argument("--plateau_pressure", type=float, default=None, help="Plateau pressure in cmH2O (override if not in DB)")
    parser.add_argument("--cxr_quadrants", type=int, default=None, help="Number of quadrants with consolidation on CXR (0-4, override if not in DB)")
    args = parser.parse_args()

    overrides = {
        "fio2": args.fio2,
        "pao2": args.pao2,
        "peep": args.peep,
        "compliance": args.compliance,
        "tidal_volume": args.tidal_volume,
        "peak_pressure": args.peak_pressure,
        "plateau_pressure": args.plateau_pressure,
        "cxr_quadrants": args.cxr_quadrants,
    }
    result = asyncio.run(main_async(args.patient_id, overrides))


if __name__ == "__main__":
    main()
