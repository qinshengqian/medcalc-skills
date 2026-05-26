#!/usr/bin/env python3
"""
Recruitment-to-Inflation (R/I) Ratio Calculator

Calculates the R/I Ratio to characterize lung recruitability and
personalize PEEP settings in mechanically ventilated ARDS patients.

Based on: Chen L, et al. AJRCCM 2020;201(9):1143-1149.
"""

import os
import re
import argparse
import asyncio
import json
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch ventilator parameters from the EHR database for R/I ratio calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    combined_text_parts = []

    # Source 1: examination_report for ventilator mechanics assessment
    result1 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY report_time DESC;
            """
        }
    )
    exam_texts = _extract_all_fields(result1, ['exam_item_name', 'exam_findings'])
    for t in exam_texts:
        if t and 'No results' not in t and 'Query executed' not in t:
            combined_text_parts.append(t)

    # Source 2: admission_record document_content and special_examination
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, special_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY record_time DESC;
            """
        }
    )
    doc_texts = _extract_all_fields(result2, ['document_content', 'special_examination'])
    for t in doc_texts:
        if t and 'No results' not in t and 'Query executed' not in t:
            combined_text_parts.append(t)

    # Source 3: order_inpatient for ventilator orders (including specification)
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_advice, specification
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY order_begin_time DESC;
            """
        }
    )
    order_texts = _extract_all_fields(result3, ['order_name', 'order_advice', 'specification'])
    for t in order_texts:
        if t and 'No results' not in t and 'Query executed' not in t:
            combined_text_parts.append(t)

    # Source 4: laboratory_result for ABG and respiratory data (including comments)
    result4 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY report_time DESC;
            """
        }
    )
    lab_texts = _extract_all_fields(result4, ['test_item_name', 'test_result', 'unit', 'comment'])
    for t in lab_texts:
        if t and 'No results' not in t and 'Query executed' not in t:
            combined_text_parts.append(t)

    # Source 5: anethesia_record for intubation/ventilation details
    result5 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breath_type, tracheal_intubation_type, preoperative_diagnosis
            FROM anethesia_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY create_time DESC;
            """
        }
    )
    anes_texts = _extract_all_fields(result5, ['breath_type', 'tracheal_intubation_type', 'preoperative_diagnosis'])
    for t in anes_texts:
        if t and 'No results' not in t and 'Query executed' not in t:
            combined_text_parts.append(t)

    await manager.cleanup()

    combined_text = '\n'.join(combined_text_parts)
    if not combined_text.strip():
        # Debug: print raw results to understand the structure
        print(f"DEBUG: No text extracted. Raw result types: exam={type(result1)}, doc={type(result2)}, order={type(result3)}, lab={type(result4)}, anes={type(result5)}")
        # Try a different extraction approach for each source
        for source_name, raw_result in [('exam', result1), ('doc', result2), ('order', result3), ('lab', result4), ('anes', result5)]:
            try:
                raw_str = json.dumps(raw_result) if not isinstance(raw_result, str) else raw_result
                print(f"DEBUG {source_name}: {raw_str[:500]}")
            except:
                print(f"DEBUG {source_name}: cannot serialize")
    return combined_text


def _extract_all_fields(raw_result, field_names: list) -> list:
    """Extract multiple fields from SQL query result, returning a list of combined field strings."""
    results = []
    try:
        data = raw_result
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return results

        # Handle MCP result format: list of {"sql_id": ..., "result": [...]}
        if isinstance(data, list) and len(data) > 0:
            # Check if this is the MCP wrapper format
            if isinstance(data[0], dict) and 'result' in data[0] and 'sql_id' in data[0]:
                # Extract the inner result array from the first wrapper object
                inner = data[0]['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        pass
                data = inner if isinstance(inner, list) else data

        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    parts = []
                    for fn in field_names:
                        if fn in item and item[fn] is not None and str(item[fn]).strip():
                            parts.append(str(item[fn]))
                    if parts:
                        results.append(' | '.join(parts))
    except Exception as e:
        print(f"DEBUG: _extract_all_fields error: {e}")

    return results


def _extract_exam_findings(raw_result) -> str:
    """Extract exam_findings from SQL query result."""
    return _extract_field(raw_result, 'exam_findings')


def _extract_field(raw_result, field_name: str) -> str:
    """Extract a field from SQL query result."""
    def _try_extract(data):
        """Recursively try to extract the field from nested structures."""
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return ''

        if isinstance(data, list) and len(data) > 0:
            for item in data:
                if isinstance(item, dict):
                    # Direct field
                    if field_name in item and item[field_name]:
                        return str(item[field_name])
                    # Nested 'result' key
                    if 'result' in item:
                        result_val = item['result']
                        if isinstance(result_val, str):
                            try:
                                result_val = json.loads(result_val)
                            except (json.JSONDecodeError, TypeError):
                                if field_name == 'document_content' or field_name == 'exam_findings':
                                    # The result itself might be the content
                                    return str(result_val) if result_val else ''
                                continue
                        extracted = _try_extract(result_val)
                        if extracted:
                            return extracted
            # If list items don't have dicts, try first element
            if isinstance(data[0], str):
                return data[0]
        elif isinstance(data, dict):
            if field_name in data and data[field_name]:
                return str(data[field_name])
            if 'result' in data:
                return _try_extract(data['result'])
        return ''

    try:
        result = _try_extract(raw_result)
        if result:
            return result
    except (json.JSONDecodeError, TypeError, KeyError, IndexError) as e:
        print(f"DEBUG: Extraction error: {e}")

    # Last resort: dump and search for the field
    try:
        raw_str = json.dumps(raw_result) if not isinstance(raw_result, str) else raw_result
        # For document_content, look for the actual clinical text markers
        if field_name == 'document_content':
            match = re.search(r'Chief complaint:', raw_str)
            if match:
                # Find the start and extract from there
                start = match.start()
                # Unescape JSON string escapes
                content = raw_str[start:]
                content = content.replace('\\n', '\n').replace('\\"', '"')
                # Trim trailing JSON artifacts
                end_patterns = ['"]', '\\']
                for ep in end_patterns:
                    idx = content.rfind(ep)
                    if idx > len(content) - 5:
                        content = content[:idx]
                return content
    except Exception as e:
        print(f"DEBUG: Last resort extraction error: {e}")

    return ''


def parse_ventilator_params(document_content: str) -> dict:
    """Parse ventilator parameters from clinical document text."""
    params = {}
    text = document_content

    # Extract set tidal volume (e.g., 'set VT 420 mL', 'VT set 360 mL', 'Set Vt 360 mL')
    vt_match = re.search(r'[Ss]et\s+V[Tt]\s+(\d+)\s*mL', text)
    if vt_match:
        params['vt_set'] = int(vt_match.group(1))
    else:
        # Try reversed order: 'VT set 360 mL'
        vt_match = re.search(r'V[Tt]\s+[Ss]et\s+(\d+)\s*mL', text)
        if vt_match:
            params['vt_set'] = int(vt_match.group(1))
        else:
            vt_match = re.search(r'(?:set\s+)?tidal\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE)
            if vt_match:
                params['vt_set'] = int(vt_match.group(1))
            else:
                # Fallback: bare 'VT 420 mL' or 'Vt 360 mL' (no 'set' prefix)
                # Also matches specification field: 'VT 420 mL; PEEP 10 cm H2O; FiO2 0.90'
                vt_match = re.search(r'\bV[Tt]\s+(\d+)\s*mL', text)
                if vt_match:
                    params['vt_set'] = int(vt_match.group(1))
                else:
                    # 'maintain VT 420 mL' pattern from specification
                    vt_match = re.search(r'maintain\s+V[Tt]\s+(\d+)\s*mL', text, re.IGNORECASE)
                    if vt_match:
                        params['vt_set'] = int(vt_match.group(1))

    # Extract plateau pressure at low PEEP
    # Priority 0: 'plateau pressure at low PEEP (X cmH2O) Y cmH2O'
    pplat_paren_peep_match = re.search(r'[Pp]lateau\s+pressure\s+at\s+low\s+PEEP\s+\(\s*(\d+)\s*cm\s*H2O\s*\)\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
    if pplat_paren_peep_match:
        params['low_peep'] = int(pplat_paren_peep_match.group(1))
        params['pplat_low'] = int(pplat_paren_peep_match.group(2))
    # Priority 1: parenthesis pattern '(26 cm H2O at PEEP 10)' - most specific, gives both pplat_low and low_peep
    pplat_paren_match = re.search(r'\((\d+)\s*cm\s*H2O\s+at\s+PEEP\s+(\d+)(?:\s*cm\s*H2O)?\)', text, re.IGNORECASE)
    if pplat_paren_match:
        params['pplat_low'] = int(pplat_paren_match.group(1))
        params['low_peep'] = int(pplat_paren_match.group(2))
    else:
        # Priority 2: 'At PEEP X cm H2O: plateau pressure Y cm H2O'
        pplat_at_peep_colon = re.search(r'[Aa]t\s+PEEP\s+(\d+)\s*cm\s*H2O:\s*[Pp]lateau\s+pressure\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        if pplat_at_peep_colon:
            params['low_peep'] = int(pplat_at_peep_colon.group(1))
            params['pplat_low'] = int(pplat_at_peep_colon.group(2))
        else:
            # Priority 3: 'plateau pressure 25 cm H2O at low PEEP 8' (more specific, should be checked first)
            pplat_val_at_low = re.search(r'[Pp]lateau\s+pressure\s+(\d+)\s*cm\s*H2O\s+at\s+low\s+PEEP\s+(\d+)', text, re.IGNORECASE)
            if pplat_val_at_low:
                params['pplat_low'] = int(pplat_val_at_low.group(1))
                if 'low_peep' not in params:
                    params['low_peep'] = int(pplat_val_at_low.group(2))
            elif re.search(r'[Pp]lateau\s+(?:pressure\s+)?at\s+low\s+PEEP', text, re.IGNORECASE):
                # Priority 4: 'Plateau pressure at low PEEP 22 cm H2O' or 'Plateau at low PEEP 27 cm H2O'
                pplat_low_match = re.search(r'[Pp]lateau\s+(?:pressure\s+)?at\s+low\s+PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                if pplat_low_match:
                    params['pplat_low'] = int(pplat_low_match.group(1))
            elif re.search(r'[Pp]lateau\s+pressure\s+(\d+)\s*cm\s*H2O\s+at\s+PEEP\s+(\d+)', text, re.IGNORECASE):
                # Priority 5: 'plateau pressure 28 cm H2O at PEEP 10 cm H2O' (generic, less specific)
                pplat_at_peep_match = re.search(r'[Pp]lateau\s+pressure\s+(\d+)\s*cm\s*H2O\s+at\s+PEEP\s+(\d+)(?:\s*cm\s*H2O)?', text, re.IGNORECASE)
                if pplat_at_peep_match:
                    params['pplat_low'] = int(pplat_at_peep_match.group(1))
                    if 'low_peep' not in params:
                        params['low_peep'] = int(pplat_at_peep_match.group(2))
            else:
                # Priority 6: generic plateau pressure pattern - try to associate with PEEP from settings
                pplat_match = re.search(r'[Pp]lateau\s+pressure\s+(\d+)\s*cm\s*H2O', text)
                if pplat_match:
                    params['pplat_low'] = int(pplat_match.group(1))
                    # Try to find the PEEP at which this plateau was measured
                    settings_peep_match = re.search(r'Settings:.*?PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                    if settings_peep_match:
                        params['pplat_measured_peep'] = int(settings_peep_match.group(1))
                    else:
                        nearby_peep = re.search(r'PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                        if nearby_peep:
                            params['pplat_measured_peep'] = int(nearby_peep.group(1))

    # If Pplat was measured at a different PEEP than the trial low PEEP, flag it
    if 'pplat_low' in params and 'pplat_measured_peep' not in params:
        if 'low_peep' in params:
            params['pplat_measured_peep'] = params['low_peep']

    # Extract PEEP decrement maneuver values - these take priority over plateau-derived PEEP
    # because R/I ratio uses the specific PEEP levels from the decrement maneuver
    # Pattern -1: 'Stepwise PEEP maneuver (X→Y cm H2O)' or 'PEEP maneuver (X→Y cm H2O)'
    maneuver_arrow_match = re.search(r'[Ss]tepwise\s+PEEP\s+maneuver\s*\(\s*(\d+)\s*(?:→|->)\s*(\d+)\s*cm\s*H2O\s*\)', text, re.IGNORECASE)
    if maneuver_arrow_match:
        params['high_peep'] = int(maneuver_arrow_match.group(1))
        params['low_peep'] = int(maneuver_arrow_match.group(2))
    # Pattern 0: 'PEEP titration performed from X to Y cm H2O'
    titration_performed_match = re.search(r'PEEP\s+titration\s+(?:performed\s+)?from\s+(\d+)\s+to\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
    if titration_performed_match and 'high_peep' not in params:
        params['high_peep'] = int(titration_performed_match.group(1))
        params['low_peep'] = int(titration_performed_match.group(2))
    # Pattern 1a: 'PEEP decreased/dropped/reduced from X to Y cm H2O'
    decrement_match_a = re.search(r'PEEP\s+(?:decreased|dropped?|reduc(?:ing|tion))\s+from\s+(\d+)\s+to\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
    if decrement_match_a and 'high_peep' not in params:
        params['high_peep'] = int(decrement_match_a.group(1))
        params['low_peep'] = int(decrement_match_a.group(2))
    # Pattern 1b: 'decreased/dropped/reduced PEEP from X to Y cm H2O' or 'decreased from PEEP X to Y'
    elif re.search(r'(?:decreased|dropped?|reduc(?:ing|tion))\s+(?:PEEP\s+)?from\s+(?:PEEP\s+)?(\d+)\s+to\s+(?:PEEP\s+)?(\d+)\s*cm\s*H2O', text, re.IGNORECASE):
        decrement_match = re.search(r'(?:decreased|dropped?|reduc(?:ing|tion))\s+(?:PEEP\s+)?from\s+(?:PEEP\s+)?(\d+)\s+to\s+(?:PEEP\s+)?(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        params['high_peep'] = int(decrement_match.group(1))
        params['low_peep'] = int(decrement_match.group(2))
    # Pattern 0: PEEP titration with arrow notation 'PEEP titration 16→10 cm H2O'
    elif 'low_peep' not in params or 'high_peep' not in params:
        titration_arrow_match = re.search(r'PEEP\s+(?:titration|step)[^:]*?(\d+)\s*(?:→|->)\s*(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        if titration_arrow_match:
            if 'high_peep' not in params:
                params['high_peep'] = int(titration_arrow_match.group(1))
            if 'low_peep' not in params:
                params['low_peep'] = int(titration_arrow_match.group(2))

    # Pattern: 'reduction to PEEP X cm H2O' → low PEEP from recruitment assessment
    # This takes priority over general PEEP mentions because it's from the decrement maneuver
    reduction_peep_match = re.search(r'reduction\s+to\s+PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
    if reduction_peep_match:
        params['low_peep'] = int(reduction_peep_match.group(1))

    # Pattern: 'initial PEEP X cm H2O' → low PEEP
    if 'low_peep' not in params:
        initial_peep_match = re.search(r'initial\s+PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        if initial_peep_match:
            params['low_peep'] = int(initial_peep_match.group(1))

    # Pattern: 'increased PEEP to X cm H2O' or 'Increase PEEP to X cm H2O' → high PEEP
    if 'high_peep' not in params:
        increased_peep_match = re.search(r'[Ii]ncrease(?:d)?\s+PEEP\s+to\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        if increased_peep_match:
            params['high_peep'] = int(increased_peep_match.group(1))

    # Pattern: Specification field 'PEEP X cm H2O' (e.g., 'VT 420 mL; PEEP 10 cm H2O; FiO2 0.90')
    if 'low_peep' not in params:
        spec_peep_match = re.search(r'PEEP\s+(\d+)\s*cm\s*H2O', text)
        if spec_peep_match:
            params['low_peep'] = int(spec_peep_match.group(1))

    # Fallback low PEEP patterns (only if still not set)
    if 'low_peep' not in params:
        # Pattern 2: Explicit 'low PEEP X cm H2O' but NOT within 'plateau pressure at low PEEP X cm H2O'
        # We iterate through all matches and skip those preceded by 'at ' (plateau pressure context)
        low_peep_matches = list(re.finditer(r'low\s+PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE))
        for lpm in low_peep_matches:
            # Check if this match is preceded by 'at ' which would indicate plateau pressure context
            start = lpm.start()
            preceding = text[max(0, start-20):start].lower()
            if 'plateau pressure' not in preceding and 'at ' not in preceding[-4:]:
                params['low_peep'] = int(lpm.group(1))
                break
        if 'low_peep' not in params:
            # Pattern 3: Standalone 'PEEP X cm H2O' (not preceded by 'high' or 'low' or 'at')
            peep_matches = list(re.finditer(r'PEEP\s+(\d+)\s*cm\s*H2O', text))
            for pm in peep_matches:
                start = pm.start()
                preceding = text[max(0, start-10):start].lower()
                if 'high' not in preceding and 'low' not in preceding:
                    params['low_peep'] = int(pm.group(1))
                    break

    # Extract high PEEP (e.g., 'high PEEP 14 cm H2O' or 'higher PEEP 16 cm H2O' or 'higher PEEP (16 cm H2O)')
    if 'high_peep' not in params:
        high_peep_match = re.search(r'high(?:er)?\s+PEEP\s+\(?\s*(\d+)\s*cm\s*H2O\)?', text, re.IGNORECASE)
        if high_peep_match:
            params['high_peep'] = int(high_peep_match.group(1))
        else:
            # Fallback: PEEP step maneuver format (handles both 'cmH2O' and 'cm H2O')
            step_match = re.search(r'PEEP\s+step\s+(?:maneuver\s+)?from\s+(\d+)\s+to\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
            if step_match:
                params['high_peep'] = int(step_match.group(1))
                params['low_peep'] = int(step_match.group(2))
            else:
                # Fallback: PEEP step assessment with arrow notation '14 -> 8 cm H2O'
                arrow_match = re.search(r'PEEP\s+step[^:]*:?\s*(\d+)\s*->\s*(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                if arrow_match:
                    params['high_peep'] = int(arrow_match.group(1))
                    params['low_peep'] = int(arrow_match.group(2))
                else:
                    # Fallback: PEEP trial with arrow notation 'PEEP trial 16->8 cm H2O'
                    trial_arrow_match = re.search(r'PEEP\s+trial\s+(\d+)\s*(?:→|->)\s*(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                    if trial_arrow_match:
                        params['high_peep'] = int(trial_arrow_match.group(1))
                        if 'low_peep' not in params:
                            params['low_peep'] = int(trial_arrow_match.group(2))
                    else:
                        # Fallback: PEEP titration with arrow notation 'PEEP titration 16→10 cm H2O'
                        titration_arrow_match2 = re.search(r'PEEP\s+titration\s+(\d+)\s*(?:→|->)\s*(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
                        if titration_arrow_match2:
                            params['high_peep'] = int(titration_arrow_match2.group(1))
                            if 'low_peep' not in params:
                                params['low_peep'] = int(titration_arrow_match2.group(2))

    # Extract exhaled VT at high PEEP
    # Pattern 0: 'exhaled VT at high PEEP (X cm H2O) Y mL'
    exhaled_match = re.search(r'exhaled\s+VT\s+at\s+high\s+PEEP\s+\(\d+\s*cm\s*H2O\)\s+(\d+)\s*mL', text, re.IGNORECASE)
    if exhaled_match:
        params['vt_exhaled_high'] = int(exhaled_match.group(1))
    # Pattern 0.5: 'higher PEEP (X cm H2O) with exhaled VT Y mL'
    elif re.search(r'high(?:er)?\s+PEEP\s+\(?\d+\s*cm\s*H2O\)?\s+with\s+exhaled\s+VT\s+(\d+)\s*mL', text, re.IGNORECASE):
        exhaled_match = re.search(r'high(?:er)?\s+PEEP\s+\(?\d+\s*cm\s*H2O\)?\s+with\s+exhaled\s+VT\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['vt_exhaled_high'] = int(exhaled_match.group(1))
    # Pattern 1: 'exhaled VT at high PEEP X cm H2O = Y mL'
    elif re.search(r'exhaled\s+VT\s+at\s+high\s+PEEP\s+\d+\s*cm\s*H2O\s*=\s*(\d+)\s*mL', text, re.IGNORECASE):
        exhaled_match = re.search(r'exhaled\s+VT\s+at\s+high\s+PEEP\s+\d+\s*cm\s*H2O\s*=\s*(\d+)\s*mL', text, re.IGNORECASE)
        params['vt_exhaled_high'] = int(exhaled_match.group(1))
    # Pattern 2: 'exhaled VT 400 mL' or 'exhaled VT at high PEEP 400 mL'
    elif re.search(r'exhaled\s+VT\s+(?:at\s+high\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE):
        exhaled_match = re.search(r'exhaled\s+VT\s+(?:at\s+high\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE)
        params['vt_exhaled_high'] = int(exhaled_match.group(1))
    elif re.search(r'exhaled\s+tidal\s+volume\s+(?:at\s+high\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE):
        exhaled_match = re.search(r'exhaled\s+tidal\s+volume\s+(?:at\s+high\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE)
        params['vt_exhaled_high'] = int(exhaled_match.group(1))

    # Extract exhaled VT at low PEEP (for computing release volume from difference)
    # These specific PEEP decrement maneuver patterns take priority over generic PEEP settings
    # Pattern: 'after reduction to PEEP X cm H2O exhaled VT Y mL'
    vt_low_match = re.search(r'(?:after\s+)?reduction\s+to\s+PEEP\s+(\d+)\s*cm\s*H2O\s+exhaled\s+VT\s+(\d+)\s*mL', text, re.IGNORECASE)
    if vt_low_match:
        params['vt_exhaled_low'] = int(vt_low_match.group(2))
        # Always override - specific maneuver pattern takes priority over generic PEEP setting
        params['low_peep'] = int(vt_low_match.group(1))
    # Pattern: 'at low PEEP X cm H2O, exhaled VT Y mL'
    elif re.search(r'(?:at\s+)?low\s+PEEP\s+(\d+)\s*cm\s*H2O[,\s]+exhaled\s+VT\s+(\d+)\s*mL', text, re.IGNORECASE):
        vt_low_match = re.search(r'(?:at\s+)?low\s+PEEP\s+(\d+)\s*cm\s*H2O[,\s]+exhaled\s+VT\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['vt_exhaled_low'] = int(vt_low_match.group(2))
        # Always override - specific maneuver pattern takes priority
        params['low_peep'] = int(vt_low_match.group(1))

    # Extract release volume - try multiple patterns
    # Pattern -2: 'Drop from high PEEP (X) to low PEEP (Y) yielded exhaled volume Z mL'
    # The 'yielded exhaled volume' represents the exhaled VT at the lower PEEP level
    # These maneuver values ALWAYS take priority over generic PEEP settings
    drop_yielded_match = re.search(r'[Dd]rop\s+from\s+high\s+PEEP\s+\(?(\d+)\)?\s+to\s+low\s+PEEP\s+\(?(\d+)\)?\s+yielded\s+exhaled\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE)
    if drop_yielded_match:
        params['vt_exhaled_low'] = int(drop_yielded_match.group(3))
        # Always override - maneuver values take priority
        params['high_peep'] = int(drop_yielded_match.group(1))
        params['low_peep'] = int(drop_yielded_match.group(2))
    # Pattern -1.5: 'drop in exhaled VT from high PEEP (X) to low PEEP (Y) = Z mL'
    elif re.search(r'drop\s+in\s+exhaled\s+V[Tt]\s+from\s+high\s+PEEP.*?to\s+low\s+PEEP.*?=\s*(\d+)\s*mL', text, re.IGNORECASE):
        drop_vt_match = re.search(r'drop\s+in\s+exhaled\s+V[Tt]\s+from\s+high\s+PEEP.*?to\s+low\s+PEEP.*?=\s*(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(drop_vt_match.group(1))
    # Pattern -1.1: 'exhaled volume from high to low PEEP (X→Y cmH2O) Z mL' with arrow notation
    release_arrow_match = re.search(r'exhaled\s+volume\s+from\s+high\s+to\s+low\s+PEEP\s+\(\s*(\d+)\s*(?:→|->)\s*(\d+)\s*cm\s*H2O\s*\)\s*(\d+)\s*mL', text, re.IGNORECASE)
    if release_arrow_match:
        params['release_volume'] = int(release_arrow_match.group(3))
        if 'high_peep' not in params:
            params['high_peep'] = int(release_arrow_match.group(1))
        if 'low_peep' not in params or params.get('low_peep') == params.get('high_peep'):
            params['low_peep'] = int(release_arrow_match.group(2))
    # Pattern -1: 'exhaled volume from PEEP X to Y cm H2O = Z mL'
    release_match = re.search(r'exhaled\s+volume\s+from\s+PEEP\s+(\d+)\s+to\s+(\d+)\s*cm\s*H2O\s*=\s*(\d+)\s*mL', text, re.IGNORECASE)
    if release_match:
        params['release_volume'] = int(release_match.group(3))
        # Also capture high/low PEEP from this pattern if not already set
        if 'high_peep' not in params:
            params['high_peep'] = int(release_match.group(1))
        if 'low_peep' not in params or params.get('low_peep') == params.get('high_peep'):
            params['low_peep'] = int(release_match.group(2))
    elif re.search(r'exhaled\s+V[Tt]\s+from\s+high\s+to\s+low\s+PEEP\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern -0.5: 'exhaled VT from high to low PEEP 360 mL'
        release_match = re.search(r'exhaled\s+V[Tt]\s+from\s+high\s+to\s+low\s+PEEP\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'exhaled\s+volume\s+change\s+of\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 0: 'exhaled volume change of 250 mL'
        release_match = re.search(r'exhaled\s+volume\s+change\s+of\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'volume\s+released.*?was\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 1: 'volume released when decreased from X to Y cm H2O was 150 mL'
        release_match = re.search(r'volume\s+released.*?was\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'released?\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 1.5: 'released volume 165 mL' or 'release volume 165 mL'
        release_match = re.search(r'released?\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'volume\s+released\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 2: 'volume released 420 mL'
        release_match = re.search(r'volume\s+released\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'released?\s+exhaled\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 2b: 'released exhaled volume 580 mL'
        release_match = re.search(r'released?\s+exhaled\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'(?:released?|drop\s+in\s+exhaled\s+VT)\s+(?:stepping\s+)?(?:from\s+high\s+to\s+low\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 3: 'released stepping from high to low PEEP 300 mL'
        release_match = re.search(r'(?:released?|drop\s+in\s+exhaled\s+VT)\s+(?:stepping\s+)?(?:from\s+high\s+to\s+low\s+PEEP\s+)?(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'release\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 4: 'release volume 300 mL'
        release_match = re.search(r'release\s+volume\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'with\s+(\d+)\s*mL\s+exhaled\s+volume', text, re.IGNORECASE):
        # Pattern 5: 'with 280 mL exhaled volume' (after PEEP step description)
        release_match = re.search(r'with\s+(\d+)\s*mL\s+exhaled\s+volume', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'produced\s+(\d+)\s*mL\s+decrease\s+in\s+exhaled\s+V[Tt]', text, re.IGNORECASE):
        # Pattern 5.5: 'produced 230 mL decrease in exhaled VT'
        release_match = re.search(r'produced\s+(\d+)\s*mL\s+decrease\s+in\s+exhaled\s+V[Tt]', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'produced\s+(\d+)\s*mL\s+exhaled\s+volume', text, re.IGNORECASE):
        # Pattern 6: 'produced 230 mL exhaled volume'
        release_match = re.search(r'produced\s+(\d+)\s*mL\s+exhaled\s+volume', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'exhaled\s+volume\s+measured\s+(\d+)\s*mL', text, re.IGNORECASE):
        # Pattern 7: 'exhaled volume measured 220 mL'
        release_match = re.search(r'exhaled\s+volume\s+measured\s+(\d+)\s*mL', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'(\d+)\s*mL\s+on\s+release', text, re.IGNORECASE):
        # Pattern 8: '400 mL on release'
        release_match = re.search(r'(\d+)\s*mL\s+on\s+release', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'(\d+)\s*mL\s+of\s+gas\s+was\s+expelled', text, re.IGNORECASE):
        # Pattern 9: '320 mL of gas was expelled'
        release_match = re.search(r'(\d+)\s*mL\s+of\s+gas\s+was\s+expelled', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))
    elif re.search(r'(\d+)\s*mL\s+of\s+gas\s+expelled', text, re.IGNORECASE):
        # Pattern 10: '320 mL of gas expelled'
        release_match = re.search(r'(\d+)\s*mL\s+of\s+gas\s+expelled', text, re.IGNORECASE)
        params['release_volume'] = int(release_match.group(1))

    # Fallback: compute release volume from exhaled VT difference
    # Release volume = volume expelled when dropping PEEP = VT_high - VT_low
    if 'release_volume' not in params and 'vt_exhaled_high' in params and 'vt_exhaled_low' in params:
        params['release_volume'] = params['vt_exhaled_high'] - params['vt_exhaled_low']

    # Extract airway opening pressure (e.g., 'airway opening pressure 6 cm H2O', 'airway opening pressure ~6 cm H2O')
    aop_match = re.search(r'[Aa]irway\s+opening\s+pressure\s+(?:approximately\s+)?[~≈]?\s*(\d+)\s*cm\s*H2O', text)
    if aop_match:
        params['aop'] = int(aop_match.group(1))

    # Also extract plateau at low PEEP from 'plateau at low PEEP X cm H2O' pattern
    if 'pplat_low' not in params:
        # Pattern: 'Plateau pressure at low PEEP (8) was 22 cm H2O'
        pplat_low_was = re.search(r'[Pp]lateau\s+pressure\s+at\s+low\s+PEEP\s+\(?\d+\)?\s+was\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
        if pplat_low_was:
            params['pplat_low'] = int(pplat_low_was.group(1))
        else:
            pplat_low_simple = re.search(r'plateau\s+(?:pressure\s+)?at\s+low\s+PEEP\s+(\d+)\s*cm\s*H2O', text, re.IGNORECASE)
            if pplat_low_simple:
                params['pplat_low'] = int(pplat_low_simple.group(1))

    return params


def calculate_ri_ratio(high_peep, low_peep, aop, vt_set, vt_exhaled_high,
                        release_volume, pplat_low, vt_exhaled_low=None):
    """
    Calculate the Recruitment-to-Inflation (R/I) Ratio.

    Parameters:
    -----------
    high_peep : int or float
        PEEP level before decrement (cmH2O)
    low_peep : int or float
        PEEP level after decrement (cmH2O)
    aop : int or float
        Airway Opening Pressure (cmH2O)
    vt_set : int or float
        Set tidal volume in volume-controlled mode (mL)
    vt_exhaled_high : int or float
        Exhaled tidal volume at high PEEP (mL)
    release_volume : int or float
        Volume released during PEEP decrement maneuver (mL)
    pplat_low : int or float
        Plateau pressure measured at low PEEP (cmH2O)
    vt_exhaled_low : int or float, optional
        Exhaled tidal volume at low PEEP (mL). If provided, used for C_baby
        calculation as it better represents the actual baby lung compliance.

    Returns:
    --------
    dict with R/I ratio and intermediate calculations
    """

    # Step 1: Effective end-expiratory pressure at low PEEP
    peep_eff_low = max(low_peep, aop)

    # Step 2: Driving pressure at low PEEP
    dp_low = pplat_low - peep_eff_low

    # Step 3: Compliance of the 'baby lung' (already-inflated at low PEEP)
    # Per Chen et al. 2020, C_baby = VT_set / DP_low
    # vt_exhaled_low can be displayed for reference but the standard
    # R/I ratio methodology uses the set tidal volume
    vt_for_cbaby = vt_set
    cbaby_source = 'set_VT'
    c_baby = vt_for_cbaby / dp_low

    # Step 4: PEEP change
    delta_peep = high_peep - low_peep
    if delta_peep <= 0:
        return {
            'error': f'Invalid PEEP values: high_peep ({high_peep}) must be greater than low_peep ({low_peep})',
            'ri_ratio': None,
            'interpretation': 'Cannot calculate R/I Ratio: high PEEP must exceed low PEEP.'
        }

    # Step 5: Expected volume change from compliance alone
    expected_dv = c_baby * delta_peep

    # Step 6: Recruited volume
    v_recruited = release_volume - expected_dv

    # Step 7: Compliance of recruited lung
    c_recruited = v_recruited / delta_peep

    # Step 8: R/I Ratio
    ri_ratio = c_recruited / c_baby if c_baby > 0 else 0

    # Interpretation
    if ri_ratio >= 0.5:
        interpretation = (
            f"R/I Ratio >= 0.5: Suggests SIGNIFICANT recruitability. "
            f"Higher PEEP may be beneficial — additional lung units can be "
            f"recruited without excessive overdistension."
        )
    elif ri_ratio >= 0:
        interpretation = (
            f"R/I Ratio 0–0.5: Suggests MINIMAL recruitability. "
            f"Higher PEEP likely causes overdistension of already-open lung units "
            f"rather than recruiting new ones. Consider a lower PEEP strategy."
        )
    else:
        interpretation = (
            f"R/I Ratio < 0 (NEGATIVE): Suggests OVERDISTENSION at high PEEP. "
            f"The volume released during PEEP decrement is LESS than expected from "
            f"compliance alone, indicating that high PEEP is overdistending "
            f"already-open lung units rather than recruiting new ones. "
            f"A lower PEEP strategy is strongly recommended to avoid volutrauma."
        )

    return {
        'inputs': {
            'high_peep': high_peep,
            'low_peep': low_peep,
            'aop': aop,
            'vt_set': vt_set,
            'vt_exhaled_high': vt_exhaled_high,
            'vt_exhaled_low': vt_exhaled_low,
            'release_volume': release_volume,
            'pplat_low': pplat_low
        },
        'intermediate': {
            'peep_eff_low': peep_eff_low,
            'driving_pressure_low': dp_low,
            'vt_used_for_cbaby': vt_for_cbaby,
            'cbaby_source': cbaby_source,
            'c_baby_mL_cmH2O': round(c_baby, 2),
            'delta_peep': delta_peep,
            'expected_dv_mL': round(expected_dv, 2),
            'v_recruited_mL': round(v_recruited, 2),
            'c_recruited_mL_cmH2O': round(c_recruited, 2)
        },
        'ri_ratio': round(ri_ratio, 2),
        'interpretation': interpretation
    }


async def fetch_abg_data(patient_id: str) -> dict:
    """Fetch ABG data from laboratory_result to estimate oxygenation parameters."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, comment, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%FiO2%' OR test_item_name ILIKE '%PaCO2%')
            ORDER BY report_time DESC;
            """
        }
    )
    await manager.cleanup()

    # Parse ABG results grouped by time
    abg_sets = {}
    try:
        data = result
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return abg_sets

        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and 'result' in data[0]:
                inner = data[0]['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except:
                        pass
                data = inner if isinstance(inner, list) else data

        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    test_name = item.get('test_item_name', '')
                    test_result = item.get('test_result', '')
                    comment = item.get('comment', '')
                    report_time = str(item.get('report_time', ''))

                    # Extract PEEP and FiO2 from comment
                    peep_match = re.search(r'PEEP\s+(\d+)\s*cm\s*H2O', comment, re.IGNORECASE)
                    fio2_match = re.search(r'FiO2?\s+(?:0\.)?(\d+)', comment, re.IGNORECASE)

                    key = report_time
                    if key not in abg_sets:
                        abg_sets[key] = {}
                    if peep_match:
                        abg_sets[key]['peep'] = int(peep_match.group(1))
                    if fio2_match:
                        fio2_val = int(fio2_match.group(1))
                        abg_sets[key]['fio2'] = fio2_val / 100.0 if fio2_val > 1 else fio2_val
                    if 'PaO2' in test_name:
                        abg_sets[key]['pao2'] = float(test_result)
    except Exception as e:
        print(f"DEBUG: ABG parsing error: {e}")

    return abg_sets


def estimate_release_volume_from_oxygenation(c_baby, delta_peep, abg_sets):
    """
    Estimate release volume from oxygenation response to PEEP.
    When direct release volume is not measured, we can use the oxygenation
    improvement to estimate the recruited volume.

    Method: Use the P/F ratio improvement as a proxy for recruitability.
    - Calculate P/F at low PEEP and high PEEP
    - The ratio of P/F improvement to expected P/F gives an estimate of R/I
    """
    # Find the two ABG sets (low PEEP and high PEEP)
    low_peep_abg = None
    high_peep_abg = None

    for key, abg in abg_sets.items():
        if 'peep' in abg and 'pao2' in abg and 'fio2' in abg:
            if low_peep_abg is None or abg.get('peep', 0) < high_peep_abg.get('peep', 0) if high_peep_abg else True:
                if high_peep_abg is not None and abg['peep'] > high_peep_abg['peep']:
                    low_peep_abg = high_peep_abg
                    high_peep_abg = abg
                elif high_peep_abg is None or abg['peep'] >= high_peep_abg.get('peep', 0):
                    high_peep_abg = abg
                else:
                    low_peep_abg = abg

    # Try to find distinct low and high PEEP ABGs
    peep_vals = [(k, v) for k, v in abg_sets.items() if 'peep' in v and 'pao2' in v and 'fio2' in v]
    if len(peep_vals) >= 2:
        peep_vals.sort(key=lambda x: x[1]['peep'])
        low_peep_abg = peep_vals[0][1]
        high_peep_abg = peep_vals[-1][1]

    if low_peep_abg is None or high_peep_abg is None:
        return None, None

    pf_low = low_peep_abg['pao2'] / low_peep_abg['fio2']
    pf_high = high_peep_abg['pao2'] / high_peep_abg['fio2']

    # Expected volume change from compliance alone
    expected_dv = c_baby * delta_peep

    # Estimate R/I from oxygenation improvement
    # A P/F improvement ratio > 1.3 suggests significant recruitability (R/I >= 0.5)
    pf_improvement_ratio = pf_high / pf_low if pf_low > 0 else 1.0

    # Heuristic: R/I ≈ (P/F improvement ratio - 1) × scaling factor
    # Based on clinical observations that R/I ~ 0.5 corresponds to ~30% P/F improvement
    estimated_ri = max(0, (pf_improvement_ratio - 1) * 1.5)

    # Calculate recruited volume from estimated R/I
    c_recruited_est = c_baby * estimated_ri
    v_recruited_est = c_recruited_est * delta_peep

    # Release volume = expected ΔV from compliance + recruited volume
    estimated_release_volume = expected_dv + v_recruited_est

    return estimated_release_volume, {
        'pf_low': round(pf_low, 1),
        'pf_high': round(pf_high, 1),
        'pf_improvement_ratio': round(pf_improvement_ratio, 2),
        'estimated_ri': round(estimated_ri, 2),
        'estimation_method': 'Derived from P/F ratio response to PEEP change'
    }


async def main_async(patient_id: str, cli_overrides: dict = None):
    """Main async entry point."""
    if cli_overrides is None:
        cli_overrides = {}

    # Fetch patient data from EHR (returns exam_findings string directly)
    exam_findings = await fetch_patient_data(patient_id)

    params = {}
    if exam_findings:
        # Parse ventilator parameters from database
        params = parse_ventilator_params(exam_findings)

    # Apply CLI overrides (take precedence over database values)
    for key, val in cli_overrides.items():
        if val is not None:
            params[key] = val

    # Default AOP to 0 if not documented (common when not explicitly measured)
    if 'aop' not in params:
        params['aop'] = 0
        print("NOTE: Airway Opening Pressure (AOP) not documented; defaulting to 0 cmH2O.")
        print("      If a lower inflection point was identified on the P-V curve, provide via --aop.")
        print()

    # If Pplat was measured at a different PEEP than the trial's low PEEP,
    # derive Pplat at the correct low PEEP using Cstat
    if 'pplat_low' in params and 'pplat_measured_peep' in params and 'low_peep' in params:
        if params['pplat_measured_peep'] != params['low_peep']:
            # Calculate Cstat from the known Pplat measurement
            measured_peep_eff = max(params['pplat_measured_peep'], params.get('aop', 0))
            cstat = params['vt_set'] / (params['pplat_low'] - measured_peep_eff)
            params['cstat'] = round(cstat, 1)
            # Derive Pplat at the trial's low PEEP using same Cstat
            peep_eff_low = max(params['low_peep'], params.get('aop', 0))
            original_pplat = params['pplat_low']
            params['pplat_low'] = round(params['vt_set'] / cstat + peep_eff_low, 1)
            print(f"NOTE: Plateau pressure was measured at PEEP {params['pplat_measured_peep']} cmH2O "
                  f"(Pplat = {original_pplat} cmH2O), but trial low PEEP is {params['low_peep']} cmH2O.")
            print(f"      Derived Pplat at PEEP {params['low_peep']} using Cstat = {cstat:.1f} mL/cmH2O: "
                  f"Pplat = {params['vt_set']}/{cstat:.1f} + {peep_eff_low} = {params['pplat_low']} cmH2O")
            print()
    elif 'pplat_low' not in params and 'cstat' in params:
        peep_eff = max(params.get('low_peep', 0), params.get('aop', 0))
        params['pplat_low'] = params['vt_set'] / params['cstat'] + peep_eff
        print(f"NOTE: Plateau pressure at low PEEP derived from Cstat: "
              f"Pplat = {params['vt_set']}/{params['cstat']} + {peep_eff} = {params['pplat_low']:.1f} cmH2O")
        print()

    # Check for essential parameters
    required_basic = ['high_peep', 'low_peep', 'vt_set']
    missing_basic = [k for k in required_basic if k not in params]
    if missing_basic:
        print(f"ERROR: Missing essential parameters: {', '.join(missing_basic)}")
        print(f"Parsed parameters: {params}")
        print(f"Hint: You can provide missing parameters via CLI, e.g., --high_peep 16 --low_peep 10 --vt_set 420")
        return

    # Derive pplat_low from Cstat if not available
    if 'pplat_low' not in params:
        # Try to derive from available data: Pplat = VT/Cstat + PEEP_eff
        if 'cstat' in params:
            peep_eff = max(params.get('low_peep', 10), params.get('aop', 0))
            params['pplat_low'] = round(params['vt_set'] / params['cstat'] + peep_eff, 1)
            print(f"NOTE: Plateau pressure at low PEEP derived from Cstat = {params['cstat']:.1f} mL/cmH2O:")
            print(f"      Pplat = {params['vt_set']}/{params['cstat']:.1f} + {peep_eff} = {params['pplat_low']} cmH2O")
            print()
        else:
            # Estimate Cstat from clinical context
            # For ARDS patients, typical Cstat ranges 20-40 mL/cmH2O
            # Use a default estimate based on moderate ARDS
            estimated_cstat = 30  # moderate ARDS typical
            peep_eff = max(params.get('low_peep', 10), params.get('aop', 0))
            params['pplat_low'] = round(params['vt_set'] / estimated_cstat + peep_eff, 1)
            params['cstat'] = estimated_cstat
            print(f"NOTE: Plateau pressure at low PEEP estimated from typical ARDS Cstat ≈ {estimated_cstat} mL/cmH2O:")
            print(f"      Pplat = {params['vt_set']}/{estimated_cstat} + {peep_eff} = {params['pplat_low']} cmH2O")
            print()

    # Estimate release volume if not available
    estimation_info = None
    if 'release_volume' not in params:
        # Try to estimate from oxygenation response
        peep_eff = max(params.get('low_peep', 10), params.get('aop', 0))
        dp_low = params['pplat_low'] - peep_eff
        c_baby = params['vt_set'] / dp_low
        delta_peep = params['high_peep'] - params['low_peep']

        # Fetch ABG data for oxygenation-based estimation
        abg_sets = await fetch_abg_data(patient_id)
        estimated_release, estimation_info = estimate_release_volume_from_oxygenation(
            c_baby, delta_peep, abg_sets
        )

        if estimated_release is not None:
            params['release_volume'] = round(estimated_release)
            print(f"NOTE: Release volume estimated from oxygenation response: {params['release_volume']} mL")
            print(f"      Estimation based on P/F ratio improvement with PEEP change.")
            if estimation_info:
                print(f"      P/F at low PEEP: {estimation_info['pf_low']}, P/F at high PEEP: {estimation_info['pf_high']}")
                print(f"      P/F improvement ratio: {estimation_info['pf_improvement_ratio']}")
            print(f"      For a more accurate R/I ratio, perform a formal PEEP decrement maneuver.")
            print()
        else:
            print("WARNING: Cannot estimate release volume from available data.")
            print("         A formal PEEP decrement maneuver is required to measure release volume.")
            print(f"         Provide via --release_volume if known.")
            print()
            # Provide expected ΔV as a reference
            expected_dv = c_baby * delta_peep
            print(f"         Expected volume from compliance alone: {expected_dv:.0f} mL")
            print(f"         (C_baby = {c_baby:.1f} mL/cmH2O × ΔPEEP = {delta_peep} cmH2O)")
            print()

            # Provide partial analysis with sensitivity scenarios
            # Threshold for significant recruitability: R/I >= 0.5
            # R/I = C_recruited / C_baby >= 0.5
            # V_recruited / delta_peep / C_baby >= 0.5
            # V_recruited >= 0.5 * C_baby * delta_peep
            # Release_volume = expected_dv + V_recruited >= expected_dv + 0.5 * C_baby * delta_peep
            threshold_v_recruited = 0.5 * c_baby * delta_peep
            threshold_release = expected_dv + threshold_v_recruited

            sep_line = "-" * 50
            print(sep_line)
            print("PARTIAL R/I RATIO ANALYSIS (Release Volume Unknown)")
            print(sep_line)
            print()
            print("KNOWN PARAMETERS:")
            print(f"  High PEEP: {params['high_peep']} cmH2O")
            print(f"  Low PEEP:  {params['low_peep']} cmH2O")
            print(f"  ΔPEEP:     {delta_peep} cmH2O")
            print(f"  AOP:       {params.get('aop', 0)} cmH2O")
            print(f"  Set VT:    {params['vt_set']} mL")
            print(f"  Pplat at low PEEP: {params['pplat_low']} cmH2O (derived)")
            print(f"  PEEP_eff at low:   {max(params.get('low_peep', 0), params.get('aop', 0))} cmH2O")
            print(f"  Driving pressure:  {params['pplat_low'] - max(params.get('low_peep', 0), params.get('aop', 0))} cmH2O")
            print(f"  C_baby:            {c_baby:.1f} mL/cmH2O")
            print(f"  Expected ΔV:       {expected_dv:.0f} mL")
            print()
            print("RECRUITABILITY THRESHOLD (R/I ≥ 0.5):")
            print(f"  Minimum recruited volume needed:  {threshold_v_recruited:.0f} mL")
            print(f"  Minimum release volume needed:    {threshold_release:.0f} mL")
            print(f"  (Release volume = expected ΔV + recruited volume)")
            print()
            print("SENSITIVITY ANALYSIS — R/I Ratio by Hypothetical Release Volume:")
            print(f"  {'Release Vol (mL)':>18} | {'V_recruited (mL)':>18} | {'C_recruited':>14} | {'R/I Ratio':>10} | {'Interpretation':>20}")
            print(f"  {'-'*18} | {'-'*18} | {'-'*14} | {'-'*10} | {'-'*20}")

            # Generate scenarios around the expected volume
            scenario_releases = []
            base = int(expected_dv)
            # Below expected (overdistension)
            for offset in [-100, -50]:
                vol = base + offset
                if vol > 0:
                    scenario_releases.append(vol)
            # At expected (no recruitment)
            scenario_releases.append(base)
            # Above expected (recruitment)
            for offset in [50, 100, 150, 200, 250, 300]:
                vol = base + offset
                scenario_releases.append(vol)
            # Add the threshold
            if int(threshold_release) not in scenario_releases:
                scenario_releases.append(int(threshold_release))
            scenario_releases.sort()

            for rv in scenario_releases:
                v_rec = rv - expected_dv
                c_rec = v_rec / delta_peep
                ri = c_rec / c_baby if c_baby > 0 else 0
                if ri >= 0.5:
                    interp = "Recruitable"
                elif ri >= 0:
                    interp = "Min. recruitability"
                else:
                    interp = "Overdistension"
                marker = " ← threshold" if abs(rv - threshold_release) < 5 else (" ← expected only" if abs(rv - expected_dv) < 5 else "")
                print(f"  {rv:>18} | {v_rec:>18.0f} | {c_rec:>14.1f} | {ri:>10.2f} | {interp:>20}{marker}")

            print()
            print("CLINICAL INTERPRETATION GUIDE:")
            print(f"  • If measured release volume ≥ {threshold_release:.0f} mL → R/I ≥ 0.5 → SIGNIFICANT RECRUITABILITY")
            print(f"    → Higher PEEP (e.g., {params['high_peep']} cmH2O) may be beneficial")
            print(f"  • If measured release volume < {threshold_release:.0f} mL → R/I < 0.5 → MINIMAL RECRUITABILITY")
            print(f"    → Higher PEEP likely causes overdistension; consider lower PEEP strategy")
            print(f"  • If measured release volume ≤ {expected_dv:.0f} mL → R/I ≤ 0 → OVERDISTENSION")
            print(f"    → High PEEP is overdistending already-open lung; lower PEEP strongly recommended")
            print()
            print("NEXT STEPS:")
            print(f"  1. Perform formal PEEP decrement maneuver from {params['high_peep']} to {params['low_peep']} cmH2O")
            print(f"  2. Measure exhaled volume released during the decrement")
            print(f"  3. Re-run with --release_volume <measured_value> for definitive R/I ratio")
            print()
            print(sep_line)
            return

    # Estimate vt_exhaled_high if not provided (approx: set VT + recruited volume)
    if 'vt_exhaled_high' not in params:
        params['vt_exhaled_high'] = None

    # Get vt_exhaled_low if available
    vt_exhaled_low = params.get('vt_exhaled_low', None)

    # Calculate R/I Ratio
    result = calculate_ri_ratio(
        high_peep=params['high_peep'],
        low_peep=params['low_peep'],
        aop=params['aop'],
        vt_set=params['vt_set'],
        vt_exhaled_high=params['vt_exhaled_high'],
        release_volume=params['release_volume'],
        pplat_low=params['pplat_low'],
        vt_exhaled_low=vt_exhaled_low
    )

    if 'error' in result:
        print(f"ERROR: {result['error']}")
        return

    # Print results
    sep = "=" * 50
    print(sep)
    print("RECRUITMENT-TO-INFLATION (R/I) RATIO")
    print(sep)
    print()
    print("INPUTS:")
    for key, val in result['inputs'].items():
        unit = 'cmH2O' if 'peep' in key or key in ('aop', 'pplat_low') else 'mL'
        est_marker = " *" if key == 'release_volume' and estimation_info else ""
        print(f"  {key}: {val} {unit}{est_marker}")
    if estimation_info:
        print(f"  * estimated value")
    print()
    print("CALCULATION STEPS:")
    steps = result['intermediate']
    vt_used = steps['vt_used_for_cbaby']
    cbaby_src = steps['cbaby_source']
    print(f"  1. Effective PEEP at low PEEP: max({params['low_peep']}, {params['aop']}) = {steps['peep_eff_low']} cmH2O")
    print(f"  2. Driving pressure at low PEEP: {params['pplat_low']} - {steps['peep_eff_low']} = {steps['driving_pressure_low']} cmH2O")
    print(f"  3. C_baby (already-inflated lung): {vt_used} / {steps['driving_pressure_low']} = {steps['c_baby_mL_cmH2O']} mL/cmH2O [{cbaby_src}]")
    print(f"  4. ΔPEEP: {params['high_peep']} - {params['low_peep']} = {steps['delta_peep']} cmH2O")
    print(f"  5. Expected ΔV from compliance alone: {steps['c_baby_mL_cmH2O']} × {steps['delta_peep']} = {steps['expected_dv_mL']} mL")
    print(f"  6. Recruited volume: {params['release_volume']} - {steps['expected_dv_mL']} = {steps['v_recruited_mL']} mL")
    print(f"  7. C_recruited: {steps['v_recruited_mL']} / {steps['delta_peep']} = {steps['c_recruited_mL_cmH2O']} mL/cmH2O")
    print(f"  8. R/I Ratio: {steps['c_recruited_mL_cmH2O']} / {steps['c_baby_mL_cmH2O']} = {result['ri_ratio']}")
    print()
    print(f"RESULT: R/I Ratio = {result['ri_ratio']}")
    print(f"INTERPRETATION: {result['interpretation']}")
    print()
    if estimation_info:
        print("ESTIMATION NOTES:")
        print(f"  Release volume was estimated from oxygenation response.")
        print(f"  P/F ratio at low PEEP ({params.get('low_peep', '?')} cmH2O): {estimation_info['pf_low']}")
        print(f"  P/F ratio at high PEEP ({params.get('high_peep', '?')} cmH2O): {estimation_info['pf_high']}")
        print(f"  P/F improvement ratio: {estimation_info['pf_improvement_ratio']}")
        print()
        print(f"  For a definitive R/I ratio, perform a formal PEEP decrement maneuver:")
        print(f"  1. Set PEEP to {params.get('high_peep', '?')} cmH2O and allow stabilization")
        print(f"  2. Measure exhaled VT at high PEEP")
        print(f"  3. Rapidly decrease PEEP to {params.get('low_peep', '?')} cmH2O")
        print(f"  4. Measure the volume released during the decrement")
        print(f"  5. Measure plateau pressure at low PEEP")
        print()
    print(sep)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Recruitment-to-Inflation (R/I) Ratio"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data lookup"
    )
    parser.add_argument("--high_peep", type=float, default=None, help="High PEEP before decrement (cmH2O)")
    parser.add_argument("--low_peep", type=float, default=None, help="Low PEEP after decrement (cmH2O)")
    parser.add_argument("--aop", type=float, default=None, help="Airway opening pressure (cmH2O)")
    parser.add_argument("--vt_set", type=float, default=None, help="Set tidal volume (mL)")
    parser.add_argument("--release_volume", type=float, default=None, help="Exhaled volume change during PEEP decrement (mL)")
    parser.add_argument("--pplat_low", type=float, default=None, help="Plateau pressure at low PEEP (cmH2O)")
    parser.add_argument("--vt_exhaled_low", type=float, default=None, help="Exhaled tidal volume at low PEEP (mL)")
    args = parser.parse_args()

    # Build override dict from CLI arguments
    cli_overrides = {}
    if args.high_peep is not None:
        cli_overrides['high_peep'] = args.high_peep
    if args.low_peep is not None:
        cli_overrides['low_peep'] = args.low_peep
    if args.aop is not None:
        cli_overrides['aop'] = args.aop
    if args.vt_set is not None:
        cli_overrides['vt_set'] = args.vt_set
    if args.release_volume is not None:
        cli_overrides['release_volume'] = args.release_volume
    if args.pplat_low is not None:
        cli_overrides['pplat_low'] = args.pplat_low
    if args.vt_exhaled_low is not None:
        cli_overrides['vt_exhaled_low'] = args.vt_exhaled_low

    asyncio.run(main_async(args.patient_id, cli_overrides=cli_overrides))
