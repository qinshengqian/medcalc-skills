#!/usr/bin/env python3
"""
SpO₂/FiO₂ Ratio Calculator

Calculates the SpO₂/FiO₂ (SF) ratio from patient EHR data,
providing a non-invasive surrogate for PaO₂/FiO₂ to classify ARDS severity.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result JSON string into a list of dicts."""
    try:
        if isinstance(raw_result, list):
            parsed = raw_result
        elif isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        else:
            return []

        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str) and ("No results" in inner or "successfully" in inner.lower()):
                    return []
            return parsed
        return []
    except (json.JSONDecodeError, TypeError, IndexError):
        return []


def convert_fio2_to_percent(fio2_val: float) -> float:
    """Convert FiO2 from fraction (0.21-1.0) to percentage (21-100)."""
    if 0.21 <= fio2_val <= 1.0:
        return fio2_val * 100
    elif 21 <= fio2_val <= 100:
        return fio2_val
    else:
        return fio2_val  # Unknown range, return as-is


async def get_spo2_from_lab(patient_id: str, manager) -> tuple:
    """Try to get SpO2 from laboratory_result table."""
    spo2_patterns = [
        "%SpO2%",
        "%spo2%",
        "%oxygen saturation%",
        "%O2 saturation%",
        "%O2 Saturation%",
        "%SaO2%",
        "%Arterial O2 saturation%",
        "%arterial oxygen saturation%",
    ]
    for pattern in spo2_patterns:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT test_result, report_time FROM laboratory_result "
                    "WHERE patient_id = '{}' "
                    "AND test_item_name ILIKE '{}' "
                    "AND is_valid = true "
                    "ORDER BY report_time DESC LIMIT 1"
                ).format(patient_id, pattern)
            },
        )
        records = parse_sql_result(result)
        if records and isinstance(records[0], dict):
            try:
                val = float(records[0]["test_result"])
                if 0 <= val <= 100:
                    return val, records[0].get("report_time"), "laboratory_result ({})".format(pattern)
            except (ValueError, TypeError, KeyError):
                continue
    return None, None, None


async def get_fio2_from_lab(patient_id: str, manager) -> tuple:
    """Try to get FiO2 from laboratory_result table."""
    fio2_patterns = [
        "%FiO2%",
        "%fio2%",
        "%inspired O2%",
        "%Oxygen therapy%",
    ]
    for pattern in fio2_patterns:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT test_result, report_time FROM laboratory_result "
                    "WHERE patient_id = '{}' "
                    "AND test_item_name ILIKE '{}' "
                    "AND is_valid = true "
                    "ORDER BY report_time DESC LIMIT 1"
                ).format(patient_id, pattern)
            },
        )
        records = parse_sql_result(result)
        if records and isinstance(records[0], dict):
            try:
                val = float(records[0]["test_result"])
                fio2_pct = convert_fio2_to_percent(val)
                if 21 <= fio2_pct <= 100:
                    return fio2_pct, records[0].get("report_time"), "laboratory_result ({})".format(pattern)
            except (ValueError, TypeError, KeyError):
                continue
    return None, None, None


def estimate_spo2_from_pao2(pao2: float, ph: float = 7.40) -> tuple:
    """
    Estimate SpO2 from PaO2 using the Hill equation for the oxyhemoglobin dissociation curve.
    Adjusts P50 for pH using the Bohr effect.

    Returns (estimated_spo2_percent, p50_adjusted).
    """
    import math as _math
    P50_standard = 26.6  # mmHg at standard conditions (pH 7.40, 37°C, PCO2 40)
    n = 2.7  # Hill coefficient
    # Bohr effect: Δlog P50 = -0.48 × ΔpH
    delta_ph = ph - 7.40
    log_P50_adjusted = _math.log10(P50_standard) + (-0.48 * delta_ph)
    P50_adjusted = 10 ** log_P50_adjusted
    spo2 = (pao2 ** n) / ((pao2 ** n) + (P50_adjusted ** n)) * 100
    return spo2, P50_adjusted


async def get_pao2_and_ph_from_lab(patient_id: str, manager) -> tuple:
    """Try to get PaO2 and pH from laboratory_result table for SpO2 estimation."""
    pao2_val = None
    ph_val = None  # Return None if not found; caller handles default

    # Get PaO2
    pao2_patterns = ["%PaO2%", "%pO2%", "%PAO2%", "%pao2%"]
    for pattern in pao2_patterns:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT test_result, report_time FROM laboratory_result "
                    "WHERE patient_id = '{}' "
                    "AND test_item_name ILIKE '{}' "
                    "AND is_valid = true "
                    "ORDER BY report_time DESC LIMIT 1"
                ).format(patient_id, pattern)
            },
        )
        records = parse_sql_result(result)
        if records and isinstance(records[0], dict):
            try:
                val = float(records[0]["test_result"])
                if 10 <= val <= 600:  # reasonable PaO2 range in mmHg
                    pao2_val = val
                    break
            except (ValueError, TypeError, KeyError):
                continue

    # Get pH (if available, for Bohr effect adjustment)
    ph_patterns = ["%pH%", "%pH (arterial)%", "%pH(arterial)%", "%blood pH%"]
    for pattern in ph_patterns:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT test_result, report_time FROM laboratory_result "
                    "WHERE patient_id = '{}' "
                    "AND test_item_name ILIKE '{}' "
                    "AND is_valid = true "
                    "ORDER BY report_time DESC LIMIT 1"
                ).format(patient_id, pattern)
            },
        )
        records = parse_sql_result(result)
        if records and isinstance(records[0], dict):
            try:
                val = float(records[0]["test_result"])
                if 6.8 <= val <= 8.0:  # reasonable pH range
                    ph_val = val
                    break
            except (ValueError, TypeError, KeyError):
                continue

    return pao2_val, ph_val


def estimate_fio2_from_nasal_cannula(flow_rate_lpm: float) -> float:
    """
    Estimate FiO2 from nasal cannula flow rate using the common clinical rule:
    Room air FiO2 = 21%, add 3-4% per L/min of nasal cannula flow.
    We use 4% per L/min as a standard approximation.
    Max nasal cannula flow is typically 6 L/min.
    """
    if flow_rate_lpm <= 0:
        return 21.0
    fio2 = 21.0 + flow_rate_lpm * 4.0
    # Cap at 45% (6 L/min nasal cannula max: 21 + 4*6 = 45)
    return min(fio2, 45.0)


def estimate_fio2_from_nrb(flow_rate_lpm: float) -> float:
    """
    Estimate FiO2 from non-rebreather mask flow rate.
    NRB at 10 L/min ≈ 80-90% FiO2; at 15 L/min ≈ 90-100% FiO2.
    Typical range: 6-15 L/min.
    """
    if flow_rate_lpm <= 0:
        return 21.0
    if flow_rate_lpm >= 15:
        return 95.0  # near-maximal NRB delivery
    elif flow_rate_lpm >= 10:
        # Linear interpolation: 10 L/min ≈ 80%, 15 L/min ≈ 95%
        return 80.0 + (flow_rate_lpm - 10) * 3.0
    elif flow_rate_lpm >= 6:
        # 6 L/min ≈ 60%, 10 L/min ≈ 80%
        return 60.0 + (flow_rate_lpm - 6) * 5.0
    else:
        # Below 6 L/min on NRB is unusual; fall back to NC estimate
        return estimate_fio2_from_nasal_cannula(flow_rate_lpm)


def estimate_fio2_from_hfnc(flow_rate_lpm: float, fio2_setting: float = None) -> float:
    """
    Estimate FiO2 from HFNC settings.
    If explicit FiO2 setting is provided, use that.
    Otherwise estimate from flow rate.
    """
    if fio2_setting is not None:
        return convert_fio2_to_percent(fio2_setting)
    # Without explicit FiO2, HFNC at 60 L/min typically delivers ~90% FiO2
    if flow_rate_lpm >= 60:
        return 90.0
    elif flow_rate_lpm >= 40:
        return 80.0
    elif flow_rate_lpm >= 20:
        return 60.0
    else:
        return 40.0


def extract_all_spo2_fio2_pairs(text: str) -> list:
    """
    Extract ALL SpO2/FiO2 pairs from clinical text, returning a list of dicts.
    Each dict has: spo2, fio2, context, device_type
    Prioritizes pairs where SpO2 and FiO2 are from the same clinical context.
    """
    if not text:
        return []

    pairs = []

    # ---- 1. SpO2 XX% on FiO2 X.XX (explicit FiO2 fraction) ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%\s+(?:on|despite|with|at)\s+FiO2\s+(\d+(?:\.\d+)?)(?:[→\-]+(\d+(?:\.\d+)?))?',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        fio2_frac = float(m.group(2))  # use first value in range
        fio2 = convert_fio2_to_percent(fio2_frac)
        pairs.append({"spo2": spo2, "fio2": fio2, "context": m.group(0), "device": "explicit_fio2"})

    # ---- 2. SpO2 XX% ... FiO2 X.XX in same sentence ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%[^.]*FiO2\s+(\d+(?:\.\d+)?)(?:[→\-]+(\d+(?:\.\d+)?))?',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        fio2_frac = float(m.group(2))
        fio2 = convert_fio2_to_percent(fio2_frac)
        # Skip if already captured by pattern 1
        if not any(p["spo2"] == spo2 and p["fio2"] == fio2 for p in pairs):
            pairs.append({"spo2": spo2, "fio2": fio2, "context": m.group(0), "device": "explicit_fio2_sent"})

    # ---- 3. FiO2 before SpO2 (reverse order) ----
    for m in re.finditer(
        r'FiO2\s+~?(\d+(?:\.\d+)?)(?:[→\-]+(\d+(?:\.\d+)?))?\s*\)?\s*(?:with|and|,|;)\s*(?:SpO2|oxygen saturation)\s+(?:about\s+|~\s*|approximately\s+)?(\d+(?:\.\d+)?)%',
        text, re.IGNORECASE
    ):
        fio2_frac = float(m.group(1))
        fio2 = convert_fio2_to_percent(fio2_frac)
        spo2 = float(m.group(3))
        pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% / FiO2 {}".format(spo2, fio2_frac), "device": "reverse_fio2_spo2"})

    # ---- 4. SpO2 on non-rebreather (NRB) at N L/min ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%\s+on\s+(?:non-?rebreather|NRB)\s+(?:at\s+)?(\d+(?:\.\d+)?)\s*L/min',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        flow_rate = float(m.group(2))
        fio2 = estimate_fio2_from_nrb(flow_rate)
        pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on NRB {} L/min → FiO2 ~{}%".format(spo2, flow_rate, fio2), "device": "NRB"})

    # ---- 5. SpO2 on HFNC with explicit FiO2 ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(?:about\s+|~\s*|approximately\s+)?(\d+(?:\.\d+)?)%[^,;.]*?(?:HFNC|high-?flow\s+nasal\s+cannula)[^,;.]*?FiO2\s+~?(\d+(?:\.\d+)?)',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        fio2_frac = float(m.group(2))
        fio2 = convert_fio2_to_percent(fio2_frac)
        pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on HFNC FiO2 {}".format(spo2, fio2_frac), "device": "HFNC"})

    # ---- 6. SpO2 on HFNC with flow rate only ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(?:about\s+|~\s*|approximately\s+)?(\d+(?:\.\d+)?)%[^,;.]*?(?:HFNC|high-?flow\s+nasal\s+cannula)\s+(?:at\s+)?(\d+(?:\.\d+)?)\s*L/min',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        flow_rate = float(m.group(2))
        fio2 = estimate_fio2_from_hfnc(flow_rate)
        # Skip if already captured by HFNC+FiO2 pattern
        if not any(p["spo2"] == spo2 and p["device"] == "HFNC" for p in pairs):
            pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on HFNC {} L/min → FiO2 ~{}%".format(spo2, flow_rate, fio2), "device": "HFNC_flow"})

    # ---- 7. SpO2 on nasal cannula at N L/min (restrict to same clause) ----
    # Use [^,.;]*? to avoid matching across different clinical states
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%\s+on\s+(\d+(?:\.\d+)?)\s*L/min\s+(?:nasal\s+cannula|NC)',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        flow_rate = float(m.group(2))
        fio2 = estimate_fio2_from_nasal_cannula(flow_rate)
        pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on nasal cannula {} L/min → FiO2 ~{}%".format(spo2, flow_rate, fio2), "device": "nasal_cannula"})

    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%[^,;]*?(?:nasal\s+cannula|NC)\s+(?:at\s+)?(\d+(?:\.\d+)?)\s*L/min',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        flow_rate = float(m.group(2))
        fio2 = estimate_fio2_from_nasal_cannula(flow_rate)
        if not any(p["spo2"] == spo2 and p["device"] == "nasal_cannula" for p in pairs):
            pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on nasal cannula {} L/min → FiO2 ~{}%".format(spo2, flow_rate, fio2), "device": "nasal_cannula"})

    # ---- 8. SpO2 on room air ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%\s+on\s+room\s+air',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        fio2 = 21.0
        pairs.append({"spo2": spo2, "fio2": fio2, "context": "SpO2 {}% on room air (FiO2 21%)".format(spo2), "device": "room_air"})

    # ---- 9. SpO2 on NN% oxygen ----
    for m in re.finditer(
        r'(?:SpO2|oxygen saturation)\s+(\d+(?:\.\d+)?)%\s+on\s+(\d+(?:\.\d+)?)%\s*(?:oxygen|O2)',
        text, re.IGNORECASE
    ):
        spo2 = float(m.group(1))
        fio2 = float(m.group(2))
        pairs.append({"spo2": spo2, "fio2": fio2, "context": m.group(0), "device": "pct_o2"})

    return pairs


def extract_ventilator_data(text: str) -> dict:
    """
    Extract post-intubation ventilator settings and ABG data from clinical text.
    Returns dict with: fio2, pao2, paco2, peep, pip, context, or None values.
    """
    result = {"fio2": None, "pao2": None, "paco2": None, "peep": None, "pip": None, "context": None}
    if not text:
        return result

    # Strategy: Find the section containing ventilator settings by looking for
    # keywords that are specific to mechanical ventilation documentation.
    # Priority: "Post-intubation" > "ventilator settings" > proximity to PEEP/PIP/ABG

    search_text = None

    # Priority 1: "Post-intubation" or "Post intubation" followed by settings
    m = re.search(r'Post[- ]?intubation', text, re.IGNORECASE)
    if m:
        start = m.start()
        search_text = text[start:start+800]

    # Priority 2: "ventilator settings" phrase
    if search_text is None:
        m = re.search(r'ventilator\s+settings', text, re.IGNORECASE)
        if m:
            start = m.start()
            search_text = text[start:start+800]

    # Priority 3: ABG section (often contains FiO2 + PaO2 pairing)
    if search_text is None:
        m = re.search(r'ABG\s+(?:on|with|at)\s+FiO2', text, re.IGNORECASE)
        if m:
            start = m.start()
            search_text = text[start:start+800]

    # Priority 4: Look for PEEP or PIP (ventilator-specific parameters)
    # that appear near an FiO2 value
    if search_text is None:
        m = re.search(r'(?:PEEP|PIP)\s+\d+', text, re.IGNORECASE)
        if m:
            # Capture surrounding context (500 chars before and after)
            start = max(0, m.start() - 200)
            search_text = text[start:m.end()+500]

    # If no specific ventilator section found, search whole text
    # but only extract values if they appear near ventilator-specific terms
    if search_text is None:
        search_text = text

    # Extract FiO2 - prefer FiO2 values that appear near ventilator terms (PEEP, PIP, ventilator, ABG)
    # First try: FiO2 in same sentence as PEEP, PIP, or ventilator
    fio2_candidates = []
    for m_fio2 in re.finditer(r'FiO2\s+(\d+(?:\.\d+)?)', text, re.IGNORECASE):
        fio2_frac = float(m_fio2.group(1))
        fio2_pct = convert_fio2_to_percent(fio2_frac)
        # Check if near ventilator terms
        context_start = max(0, m_fio2.start() - 150)
        context_end = min(len(text), m_fio2.end() + 150)
        surrounding = text[context_start:context_end]
        near_vent = bool(re.search(r'(?:PEEP|PIP|ventilator|ABG|post[- ]?intubation|cm\s*H2O)', surrounding, re.IGNORECASE))
        fio2_candidates.append({
            "fio2": fio2_pct,
            "pos": m_fio2.start(),
            "near_vent": near_vent,
            "context": surrounding
        })

    # Pick the best FiO2 candidate: prefer one near ventilator terms
    if fio2_candidates:
        vent_fio2 = [c for c in fio2_candidates if c["near_vent"]]
        if vent_fio2:
            best_fio2 = vent_fio2[0]
        else:
            best_fio2 = fio2_candidates[-1]  # last FiO2 in text (likely most recent)
        result["fio2"] = best_fio2["fio2"]

    # Extract PaO2
    m_pao2 = re.search(r'PaO2\s+(\d+(?:\.\d+)?)', search_text, re.IGNORECASE)
    if m_pao2:
        result["pao2"] = float(m_pao2.group(1))

    # Extract PaCO2
    m_paco2 = re.search(r'PaCO2\s+(\d+(?:\.\d+)?)', search_text, re.IGNORECASE)
    if m_paco2:
        result["paco2"] = float(m_paco2.group(1))

    # Extract PEEP
    m_peep = re.search(r'PEEP\s+(\d+(?:\.\d+)?)', search_text, re.IGNORECASE)
    if m_peep:
        result["peep"] = float(m_peep.group(1))

    # Extract PIP
    m_pip = re.search(r'PIP\s+(\d+(?:\.\d+)?)', search_text, re.IGNORECASE)
    if m_pip:
        result["pip"] = float(m_pip.group(1))

    if any(v is not None for k, v in result.items() if k != "context"):
        result["context"] = "ventilator/ABG data from clinical text"

    return result


def extract_spo2_fio2_from_text(text: str) -> tuple:
    """
    Extract SpO2 and FiO2 values from clinical text.
    Returns the best paired (spo2_percent, fio2_percent, context_string) or partial/None values.
    Prioritizes pairs from the same clinical context.
    """
    if not text:
        return None, None, None

    pairs = extract_all_spo2_fio2_pairs(text)

    if pairs:
        # Priority order for device type (prefer more clinically relevant)
        device_priority = {"explicit_fio2": 1, "reverse_fio2_spo2": 2, "HFNC": 3, "NRB": 4,
                          "explicit_fio2_sent": 5, "pct_o2": 6, "HFNC_flow": 7,
                          "nasal_cannula": 8, "room_air": 9}
        pairs.sort(key=lambda p: (device_priority.get(p["device"], 10), -p["spo2"]))
        best = pairs[0]
        return best["spo2"], best["fio2"], best["context"]

    # Fallback: individual value extraction
    spo2 = None
    fio2 = None
    context = None

    # SpO2 XX%
    m_spo2 = re.search(r'SpO2\s+(?:about\s+|~\s*|approximately\s+)?(\d+(?:\.\d+)?)%', text, re.IGNORECASE)
    if m_spo2:
        spo2 = float(m_spo2.group(1))

    if spo2 is None:
        m_sao2 = re.search(r'SaO2\s+(\d+(?:\.\d+)?)%', text, re.IGNORECASE)
        if m_sao2:
            spo2 = float(m_sao2.group(1))

    if spo2 is None:
        m_oxsat = re.search(r'(?:oxygen|O2)\s+saturation\s+(?:was\s+)?(\d+(?:\.\d+)?)%', text, re.IGNORECASE)
        if m_oxsat:
            spo2 = float(m_oxsat.group(1))

    # FiO2
    m_fio2 = re.search(r'FiO2\s+~?(\d+(?:\.\d+)?)(?:[→\-]+(\d+(?:\.\d+)?))?', text, re.IGNORECASE)
    if m_fio2:
        fio2_frac = float(m_fio2.group(1))
        fio2 = convert_fio2_to_percent(fio2_frac)

    if fio2 is None:
        m_pct_o2 = re.search(r'on\s+(\d+(?:\.\d+)?)%\s*(?:oxygen|O2)', text, re.IGNORECASE)
        if m_pct_o2:
            fio2 = float(m_pct_o2.group(1))
            context = m_pct_o2.group(0)

    if spo2 is not None and fio2 is not None:
        if context is None:
            context = "SpO2 {}% / FiO2 {}".format(spo2, fio2 / 100 if fio2 > 1 else fio2)
        return spo2, fio2, context

    return spo2, fio2, context


async def get_data_from_admission_record(patient_id: str, manager) -> tuple:
    """Try to get SpO2 and FiO2 from admission_record text fields.
    
    Prioritizes finding paired SpO2/FiO2 from the same field to avoid
    mixing values from different clinical contexts.
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT document_content, accessory_examination, present_illness, "
                "physical_examination, special_examination, intact_physical_examination "
                "FROM admission_record "
                "WHERE patient_id = '{}' "
                "AND is_valid = true "
                "ORDER BY record_time DESC LIMIT 1"
            ).format(patient_id)
        },
    )
    records = parse_sql_result(result)
    if not records or not isinstance(records[0], dict):
        return None, None, None, None

    rec = records[0]
    fields = ["document_content", "physical_examination", "accessory_examination", 
              "present_illness", "special_examination", "intact_physical_examination"]
    
    # First pass: look for a field that has BOTH SpO2 and FiO2
    for field in fields:
        text = rec.get(field, "")
        if text:
            spo2, fio2, context = extract_spo2_fio2_from_text(text)
            if spo2 is not None and fio2 is not None:
                return spo2, fio2, context, field

    # Second pass: combine partial matches from different fields
    best_spo2 = None
    best_fio2 = None
    best_context = None
    best_field = None
    for field in fields:
        text = rec.get(field, "")
        if text:
            spo2, fio2, context = extract_spo2_fio2_from_text(text)
            if spo2 is not None and best_spo2 is None:
                best_spo2 = spo2
                best_context = context
                best_field = field
            if fio2 is not None and best_fio2 is None:
                best_fio2 = fio2
                if best_context is None:
                    best_context = context
                if best_field is None:
                    best_field = field

    return best_spo2, best_fio2, best_context, best_field


async def get_data_from_examination_report(patient_id: str, manager) -> tuple:
    """Try to get SpO2 and FiO2 from examination_report text fields.
    
    Prioritizes finding paired SpO2/FiO2 from the same field.
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_findings, exam_conclusion, intact_exam_report "
                "FROM examination_report "
                "WHERE patient_id = '{}' "
                "AND is_valid = true "
                "ORDER BY report_time DESC LIMIT 5"
            ).format(patient_id)
        },
    )
    records = parse_sql_result(result)
    if not records or not isinstance(records, list):
        return None, None, None, None

    # First pass: look for paired SpO2/FiO2 in same field
    for rec in records:
        if not isinstance(rec, dict):
            continue
        for field in ["intact_exam_report", "exam_findings", "exam_conclusion"]:
            text = rec.get(field, "")
            if text:
                spo2, fio2, context = extract_spo2_fio2_from_text(text)
                if spo2 is not None and fio2 is not None:
                    return spo2, fio2, context, "examination_report ({})".format(field)

    # Second pass: combine partial matches
    best_spo2 = None
    best_fio2 = None
    best_context = None
    best_field = None
    for rec in records:
        if not isinstance(rec, dict):
            continue
        for field in ["intact_exam_report", "exam_findings", "exam_conclusion"]:
            text = rec.get(field, "")
            if text:
                spo2, fio2, context = extract_spo2_fio2_from_text(text)
                if spo2 is not None and best_spo2 is None:
                    best_spo2 = spo2
                    best_context = context
                    best_field = "examination_report ({})".format(field)
                if fio2 is not None and best_fio2 is None:
                    best_fio2 = fio2
                    if best_context is None:
                        best_context = context
                    if best_field is None:
                        best_field = "examination_report ({})".format(field)

    return best_spo2, best_fio2, best_context, best_field


def calculate_sf_ratio(spo2_percent: float, fio2_percent: float) -> dict:
    """
    Calculate the SpO2/FiO2 ratio and classify ARDS severity.
    """
    fio2_fraction = fio2_percent / 100.0
    sf_ratio = spo2_percent / fio2_fraction

    if sf_ratio > 235:
        ards_severity = "No ARDS"
    elif sf_ratio >= 181:
        ards_severity = "Mild ARDS"
    elif sf_ratio >= 121:
        ards_severity = "Moderate ARDS"
    else:
        ards_severity = "Severe ARDS"

    return {
        "spo2_percent": spo2_percent,
        "fio2_percent": fio2_percent,
        "fio2_fraction": round(fio2_fraction, 2),
        "sf_ratio": round(sf_ratio, 2),
        "ards_severity": ards_severity,
    }


async def main(patient_id: str):
    """Main entry point for the SpO2/FiO2 Ratio calculator."""

    print("=" * 60)
    print("SpO2/FiO2 Ratio Calculator")
    print("Patient ID: {}".format(patient_id))
    print("=" * 60)

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        spo2_value = None
        fio2_value = None
        spo2_source = None
        fio2_source = None
        warnings = []

        # ---- Step 1: Check for ventilator/intubation data first ----
        # If the patient is intubated, ventilator FiO2 + ABG PaO2 are the most relevant data
        vent_data = {"fio2": None, "pao2": None, "paco2": None, "context": None}
        for text_source_name, text_field_name, sql_func in [
            ("admission_record", None, get_data_from_admission_record),
            ("examination_report", None, get_data_from_examination_report),
        ]:
            # Get raw text for ventilator data extraction
            if text_source_name == "admission_record":
                result_raw = await manager.execute(
                    server_name="postgres_executor",
                    tool_name="run_read_only_sql",
                    arguments={
                        "query": (
                            "SELECT document_content, physical_examination, accessory_examination, "
                            "present_illness, special_examination, intact_physical_examination "
                            "FROM admission_record "
                            "WHERE patient_id = '{}' "
                            "AND is_valid = true "
                            "ORDER BY record_time DESC LIMIT 1"
                        ).format(patient_id)
                    },
                )
                records = parse_sql_result(result_raw)
                if records and isinstance(records[0], dict):
                    rec = records[0]
                    for field in ["document_content", "physical_examination", "accessory_examination",
                                  "present_illness", "special_examination", "intact_physical_examination"]:
                        text = rec.get(field, "")
                        if text:
                            vd = extract_ventilator_data(text)
                            if vd["fio2"] is not None and vent_data["fio2"] is None:
                                vent_data = vd
                                vent_data["source"] = "admission_record ({})".format(field)
                                break
            elif text_source_name == "examination_report":
                result_raw = await manager.execute(
                    server_name="postgres_executor",
                    tool_name="run_read_only_sql",
                    arguments={
                        "query": (
                            "SELECT exam_findings, exam_conclusion, intact_exam_report "
                            "FROM examination_report "
                            "WHERE patient_id = '{}' "
                            "AND is_valid = true "
                            "ORDER BY report_time DESC LIMIT 5"
                        ).format(patient_id)
                    },
                )
                records = parse_sql_result(result_raw)
                if records and isinstance(records, list):
                    for rec in records:
                        if not isinstance(rec, dict):
                            continue
                        for field in ["intact_exam_report", "exam_findings", "exam_conclusion"]:
                            text = rec.get(field, "")
                            if text:
                                vd = extract_ventilator_data(text)
                                if vd["fio2"] is not None and vent_data["fio2"] is None:
                                    vent_data = vd
                                    vent_data["source"] = "examination_report ({})".format(field)
                                    break

        # If ventilator FiO2 found (patient is intubated), use ventilator data
        if vent_data["fio2"] is not None:
            print("\nDetected ventilator/intubation data: FiO2={}%".format(vent_data["fio2"]))
            if vent_data["pao2"] is not None:
                print("  ABG PaO2={:.0f} mmHg".format(vent_data["pao2"]))
            if vent_data["paco2"] is not None:
                print("  ABG PaCO2={:.0f} mmHg".format(vent_data["paco2"]))

            fio2_value = vent_data["fio2"]
            fio2_source = vent_data.get("source", "ventilator data")

            # Check if there's an SpO2 on the ventilator from text pairs
            # Look for SpO2 paired with this FiO2 level
            all_pairs = []
            for text_source_name2 in ["admission_record", "examination_report"]:
                if text_source_name2 == "admission_record":
                    result_raw2 = await manager.execute(
                        server_name="postgres_executor",
                        tool_name="run_read_only_sql",
                        arguments={
                            "query": (
                                "SELECT document_content, physical_examination, accessory_examination, "
                                "present_illness, special_examination, intact_physical_examination "
                                "FROM admission_record "
                                "WHERE patient_id = '{}' "
                                "AND is_valid = true "
                                "ORDER BY record_time DESC LIMIT 1"
                            ).format(patient_id)
                        },
                    )
                    recs2 = parse_sql_result(result_raw2)
                    if recs2 and isinstance(recs2[0], dict):
                        for field in ["document_content", "physical_examination", "accessory_examination",
                                      "present_illness", "special_examination", "intact_physical_examination"]:
                            txt = recs2[0].get(field, "")
                            if txt:
                                all_pairs.extend(extract_all_spo2_fio2_pairs(txt))

            # Check if any pair has FiO2 matching the ventilator FiO2 (within 5%)
            vent_spo2 = None
            for pair in all_pairs:
                if abs(pair["fio2"] - fio2_value) < 5:
                    vent_spo2 = pair["spo2"]
                    print("  Found SpO2 {:.0f}% matching ventilator FiO2".format(vent_spo2))
                    break

            if vent_spo2 is not None:
                spo2_value = vent_spo2
                spo2_source = "pulse oximetry on ventilator FiO2 {}%".format(fio2_value)
            elif vent_data["pao2"] is not None:
                # Estimate SpO2 from PaO2 using Hill equation
                # Try to get pH from lab or estimate from PaCO2
                pao2_val = vent_data["pao2"]
                ph_val = 7.40  # default
                ph_source = "default (assumed normal)"

                # Try to get pH from lab first
                pao2_lab, ph_lab = await get_pao2_and_ph_from_lab(patient_id, manager)
                if ph_lab is not None and 6.8 <= ph_lab <= 8.0:
                    ph_val = ph_lab
                    ph_source = "laboratory_result"

                # If no lab pH, estimate from PaCO2 (respiratory acidosis/alkalosis)
                # Using approximation: pH ≈ 7.40 - 0.008 × (PaCO2 - 40)
                if ph_source == "default (assumed normal)" and vent_data.get("paco2") is not None:
                    paco2 = vent_data["paco2"]
                    ph_val = 7.40 - 0.008 * (paco2 - 40)
                    ph_val = max(6.8, min(8.0, ph_val))
                    ph_source = "estimated from PaCO2={:.0f} mmHg".format(paco2)
                    print("  Estimated pH {:.2f} from PaCO2 {:.0f} mmHg (respiratory acidosis adjustment)".format(ph_val, paco2))

                spo2_value, p50_adj = estimate_spo2_from_pao2(pao2_val, ph_val)
                spo2_source = "estimated from PaO2={:.0f} mmHg on FiO2 {}%, pH={:.2f} [{}] (Hill eq, P50_adj={:.1f}) [admission_record]".format(
                    pao2_val, fio2_value, ph_val, ph_source, p50_adj)
                print("\nNo SpO2 documented on ventilator. Estimated SpO2 from ABG PaO2 using Hill equation:")
                print("  PaO2 = {:.0f} mmHg, pH = {:.2f} [{}], Adjusted P50 = {:.1f} mmHg".format(pao2_val, ph_val, ph_source, p50_adj))
                print("  Estimated SpO2 = {:.1f}%".format(spo2_value))
                if ph_source != "laboratory_result":
                    warnings.append(
                        "SpO2 was estimated from PaO2 using the Hill equation (P50 adjusted for pH, {})). "
                        "This is an approximation; direct SpO2 measurement is preferred when available.".format(ph_source)
                    )
                else:
                    warnings.append(
                        "SpO2 was estimated from PaO2 using the Hill equation (P50 adjusted for measured pH). "
                        "This is an approximation; direct SpO2 measurement is preferred when available."
                    )

        # ---- Step 2: If no ventilator data, try paired SpO2/FiO2 from text ----
        if spo2_value is None or fio2_value is None:
            for text_source_name, text_source_func in [
                ("admission_record", get_data_from_admission_record),
                ("examination_report", get_data_from_examination_report),
            ]:
                t_spo2, t_fio2, t_context, t_field = await text_source_func(patient_id, manager)
                if t_spo2 is not None and t_fio2 is not None:
                    if spo2_value is None:
                        spo2_value = t_spo2
                        spo2_source = "{} ({})".format(text_source_name, t_field)
                    if fio2_value is None:
                        fio2_value = t_fio2
                        fio2_source = "{} ({})".format(text_source_name, t_field)
                    print("\nFound paired SpO2/FiO2 in {}: context='{}'".format(text_source_name, t_context))
                    break
                elif t_spo2 is not None and spo2_value is None:
                    spo2_value = t_spo2
                    spo2_source = "{} ({})".format(text_source_name, t_field)
                elif t_fio2 is not None and fio2_value is None:
                    fio2_value = t_fio2
                    fio2_source = "{} ({})".format(text_source_name, t_field)

        # ---- Step 3: Fill missing values from laboratory_result ----
        if spo2_value is None:
            spo2_value, spo2_time, spo2_source = await get_spo2_from_lab(patient_id, manager)
        if fio2_value is None:
            fio2_value, fio2_time, fio2_source = await get_fio2_from_lab(patient_id, manager)

        # ---- Step 4: If still missing, try text sources again for individual values ----
        if spo2_value is None or fio2_value is None:
            for text_source_name, text_source_func in [
                ("admission_record", get_data_from_admission_record),
                ("examination_report", get_data_from_examination_report),
            ]:
                if spo2_value is not None and fio2_value is not None:
                    break
                t_spo2, t_fio2, t_context, t_field = await text_source_func(patient_id, manager)
                if spo2_value is None and t_spo2 is not None:
                    spo2_value = t_spo2
                    spo2_source = "{} ({})".format(text_source_name, t_field)
                if fio2_value is None and t_fio2 is not None:
                    fio2_value = t_fio2
                    fio2_source = "{} ({})".format(text_source_name, t_field)

        # ---- Step 5: Estimate SpO2 from PaO2 using Hill equation (if no direct SpO2 found) ----
        if spo2_value is None:
            pao2_val, ph_val = await get_pao2_and_ph_from_lab(patient_id, manager)
            if pao2_val is not None:
                if ph_val is None:
                    ph_val = 7.40  # Default to normal pH if not measured
                    ph_source_str = "default (assumed normal)"
                else:
                    ph_source_str = "laboratory_result"
                spo2_value, p50_adj = estimate_spo2_from_pao2(pao2_val, ph_val)
                spo2_source = "estimated from PaO2={:.0f} mmHg, pH={:.2f} [{}] (Hill equation, P50_adj={:.1f})".format(pao2_val, ph_val, ph_source_str, p50_adj)
                print("\nNo direct SpO2 found. Estimated SpO2 from PaO2 using Hill equation:")
                print("  PaO2 = {:.0f} mmHg, pH = {:.2f} [{}], Adjusted P50 = {:.1f} mmHg".format(pao2_val, ph_val, ph_source_str, p50_adj))
                print("  Estimated SpO2 = {:.1f}%".format(spo2_value))
                warnings.append(
                    "SpO2 was estimated from PaO2 using the Hill equation (P50 adjusted for pH, {}). "
                    "This is an approximation; direct SpO2 measurement is preferred when available.".format(ph_source_str)
                )

        if spo2_value is None:
            print("ERROR: No SpO2 data found for this patient.")
            sys.exit(1)

        if fio2_value is None:
            print("ERROR: No FiO2 data found for this patient.")
            sys.exit(1)

        # Warn if SpO2 and FiO2 come from truly different sources
        # Don't warn if SpO2 was estimated from data in the same text source as FiO2
        spo2_base_source = spo2_source.split("estimated from")[0].strip() if "estimated from" in spo2_source else spo2_source
        fio2_base_source = fio2_source
        # Check if both originate from the same table/field
        same_origin = False
        if "admission_record" in spo2_source and "admission_record" in fio2_source:
            same_origin = True
        elif "examination_report" in spo2_source and "examination_report" in fio2_source:
            same_origin = True
        elif "laboratory_result" in spo2_source and "laboratory_result" in fio2_source:
            same_origin = True

        if spo2_source != fio2_source and not same_origin:
            warnings.append(
                "SpO2 and FiO2 come from different sources ({} vs {}). "
                "This may represent different clinical timepoints and affect accuracy.".format(spo2_source, fio2_source)
            )

        # Round SpO2 for display if estimated
        spo2_display = round(spo2_value, 1) if spo2_value != int(spo2_value) else spo2_value

        print("\nRetrieved Data:")
        print("  SpO2: {}% (source: {})".format(spo2_display, spo2_source))
        print("  FiO2: {}% (source: {})".format(fio2_value, fio2_source))

        if warnings:
            print("\nWarnings:")
            for w in warnings:
                print("  - {}".format(w))

        # Validate inputs
        if spo2_value > 100 or spo2_value < 0:
            print("ERROR: SpO2 value {}% is out of valid range (0-100%).".format(spo2_value))
            sys.exit(1)

        if fio2_value > 100 or fio2_value < 21:
            print("ERROR: FiO2 value {}% is out of valid range (21-100%).".format(fio2_value))
            sys.exit(1)

        # Calculate SF ratio
        result = calculate_sf_ratio(spo2_value, fio2_value)

        print("\nCalculation:")
        print("  FiO2 fraction:   {}".format(result['fio2_fraction']))
        print("  SF Ratio:        SpO2 / FiO2(fraction) = {} / {} = {}".format(spo2_value, result['fio2_fraction'], result['sf_ratio']))

        print("\nInterpretation:")
        print("  SF Ratio:        {}".format(result['sf_ratio']))
        print("  ARDS Severity:   {}".format(result['ards_severity']))

        print("\nReference (SF Ratio -> ARDS Classification):")
        print("  > 235     -> No ARDS (equivalent PF > 300)")
        print("  181 - 235 -> Mild ARDS (equivalent PF 200-300)")
        print("  121 - 180 -> Moderate ARDS (equivalent PF 100-200)")
        print("  <= 120    -> Severe ARDS (equivalent PF <= 100)")

        # Clinical note
        print("\nClinical Note:")
        if result['sf_ratio'] <= 120:
            print("  The SF ratio of {} indicates SEVERE hypoxemia consistent with Severe ARDS.".format(result['sf_ratio']))
            print("  This corresponds to an estimated PF ratio <= 100 mmHg.")
            print("  Consider aggressive ventilator management (low tidal volume, adequate PEEP),")
            print("  prone positioning, and neuromuscular blockade as indicated.")
        elif result['sf_ratio'] <= 180:
            print("  The SF ratio of {} indicates MODERATE hypoxemia consistent with Moderate ARDS.".format(result['sf_ratio']))
            print("  This corresponds to an estimated PF ratio of 100-200 mmHg.")
            print("  Ensure lung-protective ventilation and monitor for deterioration.")
        elif result['sf_ratio'] <= 235:
            print("  The SF ratio of {} indicates MILD hypoxemia consistent with Mild ARDS.".format(result['sf_ratio']))
            print("  This corresponds to an estimated PF ratio of 200-300 mmHg.")
        else:
            print("  The SF ratio of {} does not meet ARDS criteria by SF ratio.".format(result['sf_ratio']))
            print("  This corresponds to an estimated PF ratio > 300 mmHg.")

        if spo2_value > 97:
            print("  WARNING: SpO2 > 97% - SF ratio loses discrimination at high SpO2")
            print("  due to the flat upper portion of the oxyhemoglobin dissociation curve.")
            print("  An arterial blood gas for PF ratio is recommended.")

        print("\n" + "=" * 60)

        # Output JSON for programmatic use
        output = {
            "patient_id": patient_id,
            **result,
            "spo2_source": spo2_source,
            "fio2_source": fio2_source,
        }
        print("\nJSON Output:")
        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate SpO2/FiO2 Ratio for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the SF ratio for",
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
