#!/usr/bin/env python3
"""
Clinical Pulmonary Infection Score (CPIS) for Ventilator-Associated Pneumonia (VAP)

Calculates CPIS based on EHR data including temperature, WBC, tracheal secretions,
oxygenation (PaO2/FiO2), chest X-ray findings, and microbiology results.
"""

import argparse
import asyncio
import json
import os
import sys
import traceback

from mymcp.manager import MCPManager


def _parse_mcp_result(result):
    """Parse MCP manager execution result into a list of row dictionaries.

    MCP SQL results come as JSON string: [{"sql_id": 0, "result": [...rows...]}]
    This function extracts the actual row data from the nested structure.
    """
    # Parse string to Python object
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(result, list):
        parsed = result
    elif isinstance(result, dict):
        parsed = [result]
    else:
        return []

    # Handle the standard MCP SQL format: [{"sql_id": N, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            # Extract the actual rows from the 'result' key
            rows = first['result']
            if isinstance(rows, list):
                return rows
            if isinstance(rows, str):
                try:
                    return json.loads(rows)
                except (json.JSONDecodeError, TypeError):
                    return []
        # If it's already a list of row dicts (no sql_id wrapper)
        return parsed

    return []


def score_temperature(temp_c):
    """Score temperature component (0-2)."""
    if temp_c is None:
        return 0
    if 36.5 <= temp_c <= 38.4:
        return 0
    elif 38.5 <= temp_c <= 38.9:
        return 1
    else:
        return 2


def score_wbc(wbc, bands_percent=None, bands_absolute=None):
    """Score WBC component (0-2).

    Significant left shift: band forms >=50% or band neutrophils absolute elevated
    (commonly elevated if >0.8 x10^3/uL).
    """
    if wbc is None:
        return 0
    if 4 <= wbc <= 11:
        return 0
    elif 11 < wbc < 17:
        has_left_shift = False
        if bands_percent is not None and bands_percent >= 50:
            has_left_shift = True
        if bands_absolute is not None and bands_absolute > 0.8:
            has_left_shift = True
        return 2 if has_left_shift else 1
    else:
        return 2


def score_secretions(secretions_desc):
    """Score tracheal secretions component (0-2)."""
    if secretions_desc is None:
        return 0
    desc = secretions_desc.lower()
    # Check for negation of purulent first (nonpurulent, non-purulent)
    if any(neg in desc for neg in ['nonpurulent', 'non-purulent', 'no purulent', 'without purulent']):
        return 1  # Non-purulent but present
    if 'purulent' in desc:
        return 2
    elif any(word in desc for word in ['present', 'mucoid', 'thick']):
        return 1
    else:
        return 0


def score_oxygenation(pao2, fio2):
    """Score PaO2/FiO2 component (0-2).
    
    FiO2 may be stored as a percentage (e.g., 40) or fraction (e.g., 0.4).
    If FiO2 > 1, it is assumed to be a percentage and will be divided by 100.
    """
    if pao2 is None or fio2 is None or fio2 == 0:
        return 0
    # Convert FiO2 from percentage to fraction if needed
    fio2_fraction = fio2 / 100.0 if fio2 > 1 else fio2
    ratio = pao2 / fio2_fraction
    if ratio >= 240:
        return 0
    elif 175 <= ratio <= 239:
        return 1
    else:
        return 2


def _is_negated(text, keyword):
    """Check if a keyword is negated in the text (e.g., 'no consolidation', 'without consolidation')."""
    import re
    # Look for negation words within ~5 words before the keyword
    negation_patterns = [
        r'no\s+(?:\w+\s+){0,5}' + keyword,
        r'without\s+(?:\w+\s+){0,5}' + keyword,
        r'not\s+(?:\w+\s+){0,5}' + keyword,
        r'absent\s+(?:\w+\s+){0,5}' + keyword,
        r'clear\s+(?:\w+\s+){0,5}' + keyword,
        r'denied\s+(?:\w+\s+){0,5}' + keyword,
        r'negative\s+(?:\w+\s+){0,5}' + keyword,
        r'free\s+of\s+(?:\w+\s+){0,5}' + keyword,
    ]
    for pattern in negation_patterns:
        if re.search(pattern, text):
            return True
    return False


def score_cxr(findings, conclusion):
    """Score chest X-ray infiltrates component (0-2)."""
    text = ' '.join([str(findings or ''), str(conclusion or '')]).lower()
    
    localized_terms = ['consolidation', 'localized', 'lobe', 'segmental']
    diffuse_terms = ['diffuse', 'patchy', 'bilateral infiltrate', 'interstitial']
    
    # Check for localized infiltrate (score 2)
    for term in localized_terms:
        if term in text:
            if not _is_negated(text, term):
                return 2
    
    # Check for diffuse/patchy infiltrate (score 1)
    for term in diffuse_terms:
        if term in text:
            if not _is_negated(text, term):
                return 1
    
    return 0


def score_microbiology(gram_stain, culture_result):
    """Score microbiology component (0-2).

    Score 2 if same organism on Gram stain and culture, or heavy growth,
    or both Gram stain and culture show pathogenic bacteria (concordant).
    Score 1 if moderate growth or pathogen cultured without Gram stain correlation.
    """
    gram_text = str(gram_stain or '').lower()
    culture_text = str(culture_result or '').lower()

    if not gram_text and not culture_text:
        return 0

    if '4+' in culture_text or 'heavy' in culture_text:
        return 2

    # Check for concordant pathogenic bacteria on both Gram stain and culture
    # This handles generic text like 'Pathogenic bacteria observed' on both
    gram_has_pathogen = any(kw in gram_text for kw in ['pathogenic bacteria', 'pathogenic organism'])
    culture_has_pathogen = any(kw in culture_text for kw in ['pathogenic bacteria', 'pathogenic organism'])
    if gram_has_pathogen and culture_has_pathogen:
        return 2

    gram_stain_organisms = {
        'gram-negative rods': ['pseudomonas', 'e. coli', 'klebsiella', 'enterobacter',
                               'acinetobacter', 'proteus', 'serratia', 'gram-negative'],
        'gram-positive cocci': ['staphylococcus', 'streptococcus', 'enterococcus',
                                'pneumococcus', 'gram-positive'],
        'gram-positive rods': ['corynebacterium', 'listeria', 'gram-positive rod'],
        'gram-negative cocci': ['neisseria', 'moraxella', 'gram-negative cocci']
    }

    same_organism = False
    for gram_type, organisms in gram_stain_organisms.items():
        if gram_type in gram_text:
            for org in organisms:
                if org in culture_text:
                    same_organism = True
                    break
        if same_organism:
            break

    if same_organism:
        return 2

    if '2+' in culture_text or '3+' in culture_text or 'moderate' in culture_text:
        return 1

    if culture_text and any(bug in culture_text for bug in
        ['pseudomonas', 'staphylococcus', 'streptococcus', 'klebsiella',
         'e. coli', 'acinetobacter', 'enterobacter', 'haemophilus']):
        return 1

    # If Gram stain shows bacteria and culture is positive (any growth), score 2
    if gram_text and culture_text and ('isolated' in culture_text or 'positive' in culture_text or '>' in culture_text):
        return 2

    return 0


async def main():
    parser = argparse.ArgumentParser(description='Calculate CPIS for VAP')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Query vital signs for temperature
        temp_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT temperature, sputum_volume, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND temperature IS NOT NULL
                ORDER BY measure_time DESC LIMIT 1
            """}
        )
        temp_data = _parse_mcp_result(temp_result)
        temp_c = None
        if temp_data:
            try:
                temp_c = float(temp_data[0].get('temperature', temp_data[0].get('Temperature')))
            except (ValueError, TypeError, KeyError):
                temp_c = None

        # 2. Query laboratory results for WBC, bands, PaO2, FiO2
        lab_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT test_item_name, test_result, unit, sample_name, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%WBC%'
                     OR test_item_name ILIKE '%白细胞%'
                     OR test_item_name ILIKE '%white blood%'
                     OR test_item_name ILIKE '%PaO2%'
                     OR test_item_name ILIKE '%pO2%'
                     OR test_item_name ILIKE '%氧分压%'
                     OR test_item_name ILIKE '%FiO2%'
                     OR test_item_name ILIKE '%吸入氧%'
                     OR test_item_name ILIKE '%Band neutrophils%'
                     OR test_item_name ILIKE '%杆状核%')
                ORDER BY report_time DESC
            """}
        )
        lab_data = _parse_mcp_result(lab_result)

        wbc = None
        bands_percent = None
        bands_absolute = None
        pao2 = None
        fio2 = None

        # Prioritize arterial blood samples for blood gas values
        for item in lab_data:
            name = item.get('test_item_name', '').lower()
            sample = item.get('sample_name', '').lower()
            result_str = item.get('test_result', '')
            try:
                value = float(result_str)
            except (ValueError, TypeError):
                continue

            if 'wbc' in name or 'white blood' in name or '白细胞' in name:
                if wbc is None:
                    wbc = value
            elif 'band' in name and '%' in item.get('test_item_name', ''):
                bands_percent = value
            elif 'band' in name and 'absolute' in name:
                bands_absolute = value
            elif ('pao2' in name or 'po2' in name or '氧分压' in name) and 'ratio' not in name and 'fio2' not in name:
                # Prioritize arterial blood samples; exclude PaO2/FiO2 ratio rows
                if 'arterial' in sample or '动脉' in sample or pao2 is None:
                    pao2 = value
            elif ('fio2' in name or '吸入氧' in name) and 'device' not in name and 'ratio' not in name and 'pao2' not in name:
                # Prioritize arterial blood samples for FiO2; skip device entries and ratio rows
                if 'arterial' in sample or '动脉' in sample or fio2 is None:
                    fio2 = value

        # 3. Query examination report for CXR findings - get ALL CXR reports
        cxr_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT exam_findings, exam_conclusion, exam_item_name, exam_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (exam_item_name ILIKE '%胸%'
                     OR exam_item_name ILIKE '%chest%'
                     OR exam_item_name ILIKE '%CXR%'
                     OR exam_item_name ILIKE '%肺%'
                     OR exam_item_name ILIKE '%X-ray%'
                     OR exam_item_name ILIKE '%radiograph%')
                ORDER BY exam_time DESC
            """}
        )
        cxr_data = _parse_mcp_result(cxr_result)
        # Evaluate all CXR reports and pick the one with the most severe finding
        # Localized (2) > Diffuse/patchy (1) > No infiltrate (0)
        cxr_findings = None
        cxr_conclusion = None
        best_cxr_score = -1
        for row in cxr_data:
            f = row.get('exam_findings')
            c = row.get('exam_conclusion')
            s = score_cxr(f, c)
            if s > best_cxr_score:
                best_cxr_score = s
                cxr_findings = f
                cxr_conclusion = c

        # 4. Query microbiology (Gram stain and culture)
        micro_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT test_item_name, test_result, sample_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%gram%'
                     OR test_item_name ILIKE '%革兰%'
                     OR test_item_name ILIKE '%culture%'
                     OR test_item_name ILIKE '%培养%'
                     OR test_item_name ILIKE '%Pseudomonas%'
                     OR test_item_name ILIKE '%sputum%'
                     OR test_item_name ILIKE '%痰%'
                     OR test_item_name ILIKE '%aspirate%')
                ORDER BY report_time DESC LIMIT 10
            """}
        )
        micro_data = _parse_mcp_result(micro_result)

        gram_stain = None
        culture_result = None
        for item in micro_data:
            name = item.get('test_item_name', '').lower()
            if 'gram' in name or '革兰' in name:
                gram_stain = item.get('test_result')
            elif 'culture' in name or '培养' in name:
                culture_result = item.get('test_result')

        # 5. Query admission record for clinical context (secretions, FiO2)
        admit_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT physical_examination, accessory_examination, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                LIMIT 1
            """}
        )
        admit_data = _parse_mcp_result(admit_result)
        admit_pe = ''
        admit_ae = ''
        admit_pi = ''
        if admit_data:
            admit_pe = str(admit_data[0].get('physical_examination', '') or '').lower()
            admit_ae = str(admit_data[0].get('accessory_examination', '') or '').lower()
            admit_pi = str(admit_data[0].get('present_illness', '') or '').lower()

        # 6. Determine tracheal secretions description
        # Check vital_signs sputum_volume first, then admission record
        secretions_desc = 'none'
        if temp_data:
            sputum = temp_data[0].get('sputum_volume')
            if sputum and sputum.strip():
                secretions_desc = sputum
        if secretions_desc == 'none':
            # Search admission record for secretion descriptions
            import re
            admit_all = admit_pe + ' ' + admit_ae + ' ' + admit_pi
            # Look for purulent secretions, but check for negation first
            has_negated_purulent = any(neg in admit_all for neg in ['nonpurulent', 'non-purulent', 'no purulent', 'without purulent'])
            if 'purulent' in admit_all and not has_negated_purulent:
                secretions_desc = 'purulent'
            elif has_negated_purulent or any(w in admit_all for w in ['secretions', 'sputum', 'mucoid']):
                secretions_desc = 'non-purulent'

        # 7. If FiO2 not in lab results, try to extract from admission record
        if fio2 is None:
            import re
            admit_all = admit_pe + ' ' + admit_ae + ' ' + admit_pi
            # Look for patterns like 'FiO2 60%' or 'FiO2 0.6' or '60% FiO2'
            fio2_match = re.search(r'fio2\s*(\d+(?:\.\d+)?)\s*%?', admit_all)
            if fio2_match:
                extracted_val = float(fio2_match.group(1))
                fio2 = extracted_val  # could be 60 (percent) or 0.6 (fraction)
            else:
                # Try reverse pattern 'on X% FiO2'
                fio2_match2 = re.search(r'(\d+(?:\.\d+)?)\s*%\s*fio2', admit_all)
                if fio2_match2:
                    fio2 = float(fio2_match2.group(1))

        # 8. Check multiple CXR reports for localized infiltrate
        # Re-query for all CXR reports and find the most severe finding
        cxr_all_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"""
                SELECT exam_findings, exam_conclusion, exam_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (exam_item_name ILIKE '%胸%'
                     OR exam_item_name ILIKE '%chest%'
                     OR exam_item_name ILIKE '%CXR%'
                     OR exam_item_name ILIKE '%肺%'
                     OR exam_item_name ILIKE '%X-ray%'
                     OR exam_item_name ILIKE '%radiograph%')
                ORDER BY exam_time DESC
            """}
        )
        cxr_all_data = _parse_mcp_result(cxr_all_result)
        # Find the highest scoring CXR
        cxr_score = 0
        cxr_findings = None
        cxr_conclusion = None
        for row in cxr_all_data:
            f = row.get('exam_findings')
            c = row.get('exam_conclusion')
            s = score_cxr(f, c)
            if s > cxr_score:
                cxr_score = s
                cxr_findings = f
                cxr_conclusion = c

        # 9. Calculate CPIS components
        temp_score = score_temperature(temp_c)
        wbc_score = score_wbc(wbc, bands_percent, bands_absolute)
        secretions_score = score_secretions(secretions_desc)
        oxygenation_score = score_oxygenation(pao2, fio2)
        micro_score = score_microbiology(gram_stain, culture_result)

        total_cpis = temp_score + wbc_score + secretions_score + oxygenation_score + cxr_score + micro_score
        risk_category = 'High' if total_cpis >= 6 else 'Low'

        # 7. Output results
        fio2_fraction = fio2 / 100.0 if fio2 and fio2 > 1 else fio2
        pao2_fio2_ratio = round(pao2 / fio2_fraction, 1) if pao2 and fio2_fraction and fio2_fraction != 0 else None

        result = {
            'patient_id': patient_id,
            'components': {
                'temperature': {'value': temp_c, 'score': temp_score},
                'wbc': {'value': wbc, 'bands_percent': bands_percent, 'bands_absolute': bands_absolute, 'score': wbc_score},
                'tracheal_secretions': {'description': secretions_desc, 'score': secretions_score},
                'pao2_fio2_ratio': {'pao2': pao2, 'fio2': fio2, 'ratio': pao2_fio2_ratio, 'score': oxygenation_score},
                'cxr_infiltrates': {'findings': cxr_findings, 'conclusion': cxr_conclusion, 'score': cxr_score},
                'microbiology': {'gram_stain': gram_stain, 'culture': culture_result, 'score': micro_score}
            },
            'total_cpis': total_cpis,
            'risk_category': risk_category,
            'interpretation': (
                f'CPIS = {total_cpis} (>=6): High probability of VAP. '
                'Recommend initiating empiric antibiotic therapy.'
                if total_cpis >= 6
                else f'CPIS = {total_cpis} (<6): Low probability of VAP. '
                'Consider withholding or discontinuing antibiotics; monitor closely.'
            )
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        try:
            await manager.cleanup()
        except Exception:
            pass


if __name__ == '__main__':
    asyncio.run(main())