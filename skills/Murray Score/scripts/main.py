#!/usr/bin/env python3
"""
Murray Score (Lung Injury Score) Calculator

Calculates the Murray Lung Injury Score based on:
1. Chest X-ray: number of quadrants with alveolar consolidation
2. PaO2/FiO2 ratio
3. PEEP level (if on mechanical ventilation)
4. Static compliance (if on mechanical ventilation)

Final score = sum of component scores / number of scored components
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(data) -> list:
    """Parse MCP result: a JSON string like [{"sql_id": 0, "result": [...]}]."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
    return []


async def query_db(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return parse_mcp_result(result)


def score_chest_xray(findings: str, conclusion: str) -> int:
    """
    Score the chest X-ray component based on the number of quadrants
    with alveolar consolidation.
    
    Quadrants: Right Upper, Right Lower, Left Upper, Left Lower
    """
    combined_text = (findings or "") + " " + (conclusion or "")
    combined_text = combined_text.lower()
    
    quadrants_affected = 0
    
    # Check for bilateral/diffuse patterns first
    if any(term in combined_text for term in ["bilateral", "diffuse", "multifocal", "widespread"]):
        # Count specific quadrants or estimate
        right_lower = any(t in combined_text for t in ["right lower", "rll", "right base"])
        right_upper = any(t in combined_text for t in ["right upper", "rul", "right apex"])
        left_lower = any(t in combined_text for t in ["left lower", "lll", "left base"])
        left_upper = any(t in combined_text for t in ["left upper", "lul", "left apex"])
        
        # Count explicitly mentioned quadrants
        explicit_count = sum([right_lower, right_upper, left_lower, left_upper])
        if explicit_count >= 3:
            quadrants_affected = explicit_count
        elif explicit_count >= 2:
            quadrants_affected = explicit_count
        else:
            # If bilateral/diffuse/multifocal but no specific quadrants, estimate 3-4
            if "diffuse" in combined_text or "widespread" in combined_text:
                quadrants_affected = 4
            else:
                quadrants_affected = 3
    else:
        # Check individual quadrants
        right_lower = any(t in combined_text for t in ["right lower", "rll", "right base"])
        right_upper = any(t in combined_text for t in ["right upper", "rul", "right apex"])
        left_lower = any(t in combined_text for t in ["left lower", "lll", "left base"])
        left_upper = any(t in combined_text for t in ["left upper", "lul", "left apex"])
        
        # Also check for right/left lung involvement (2 quadrants per side)
        right_lung = any(t in combined_text for t in ["right lung", "right side", "right hemithorax", "entire right"])
        left_lung = any(t in combined_text for t in ["left lung", "left side", "left hemithorax", "entire left"])
        
        # Check for lobe terms that might indicate specific quadrants
        right_middle = any(t in combined_text for t in ["right middle", "rml"])
        
        explicit_count = sum([right_lower, right_upper, left_lower, left_upper])
        
        if right_lung and not (right_lower or right_upper):
            explicit_count += 2
        if left_lung and not (left_lower or left_upper):
            explicit_count += 2
        
        # Handle patchy opacities at a base (1 quadrant per base)
        if "patchy" in combined_text and not explicit_count:
            if "right base" in combined_text or "left base" in combined_text:
                explicit_count = 1
        
        quadrants_affected = explicit_count
    
    # Map to score (0-4)
    score = min(quadrants_affected, 4)
    return score


def score_pao2_fio2(pao2: float, fio2: float) -> tuple:
    """
    Score the PaO2/FiO2 component.
    
    Returns (ratio, score)
    """
    if fio2 <= 0:
        return None, None
    
    ratio = pao2 / fio2
    
    if ratio >= 400:
        score = 0
    elif ratio >= 300:
        score = 1
    elif ratio >= 200:
        score = 2
    elif ratio >= 100:
        score = 3
    else:
        score = 4
    
    return ratio, score


def score_peep(peep: float) -> int:
    """Score the PEEP component."""
    if peep is None:
        return None
    if peep <= 5:
        return 0
    elif peep <= 8:
        return 1
    elif peep <= 11:
        return 2
    elif peep <= 14:
        return 3
    else:
        return 4


def score_compliance(compliance: float) -> int:
    """Score the static compliance component."""
    if compliance is None:
        return None
    if compliance >= 80:
        return 0
    elif compliance >= 60:
        return 1
    elif compliance >= 40:
        return 2
    elif compliance >= 20:
        return 3
    else:
        return 4


def interpret_murray(score: float) -> str:
    """Interpret the final Murray Score."""
    if score == 0:
        return "No lung injury"
    elif score <= 2.5:
        return "Mild to moderate lung injury (ALI)"
    else:
        return "Severe lung injury (ARDS)"


async def calculate_murray_score(patient_id: str):
    """Main function to calculate Murray Score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # 1. Get chest X-ray / chest imaging findings
        # Prioritize chest radiograph over ultrasound for Murray Score
        cxr_sql = f"""
            SELECT exam_findings, exam_conclusion, report_time, exam_type, exam_item_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND is_valid = true
            AND (
                exam_type ILIKE '%放射%' OR exam_type ILIKE '%影像%' OR exam_type ILIKE '%X线%'
                OR exam_type ILIKE '%X-ray%' OR exam_type ILIKE '%CT%'
                OR exam_type ILIKE '%Radiograph%' OR exam_type ILIKE '%Radiography%'
                OR exam_type ILIKE '%Ultrasound%'
                OR exam_item_name ILIKE '%胸%' OR exam_item_name ILIKE '%chest%'
                OR exam_item_name ILIKE '%肺%' OR exam_item_name ILIKE '%lung%'
                OR exam_item_name ILIKE '%radiograph%' OR exam_item_name ILIKE '%x-ray%'
                OR exam_site ILIKE '%胸%' OR exam_site ILIKE '%chest%'
                OR exam_site ILIKE '%Thorax%' OR exam_site ILIKE '%lung%'
            )
            ORDER BY 
                CASE 
                    WHEN exam_type ILIKE '%Radiograph%' OR exam_type ILIKE '%Radiography%' OR exam_type ILIKE '%放射%' THEN 0
                    WHEN exam_type ILIKE '%CT%' THEN 1
                    WHEN exam_type ILIKE '%Ultrasound%' THEN 3
                    ELSE 2
                END ASC,
                report_time DESC
            LIMIT 5
        """
        cxr_results = await query_db(manager, cxr_sql)
        
        cxr_findings = ""
        cxr_conclusion = ""
        if cxr_results:
            latest_cxr = cxr_results[0]
            if isinstance(latest_cxr, dict):
                cxr_findings = latest_cxr.get("exam_findings", "") or ""
                cxr_conclusion = latest_cxr.get("exam_conclusion", "") or ""
            
        # 2. Get blood gas data (PaO2, FiO2)
        bg_sql = f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND is_valid = true
            AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%PO2%'
                 OR test_item_name ILIKE '%pO2%' OR test_item_name ILIKE '%FiO2%'
                 OR test_item_name ILIKE '%氧分压%' OR test_item_name ILIKE '%吸入氧%'
                 OR test_item_name ILIKE '%pao2%' OR test_item_name ILIKE '%fio2%'
                 OR test_item_name ILIKE '%po2%' OR test_item_name ILIKE '%oxygen%'
                 OR test_item_name ILIKE '%氧%')
            ORDER BY report_time DESC
            LIMIT 20
        """
        bg_results = await query_db(manager, bg_sql)
        
        pao2 = None
        fio2 = None
        for row in bg_results:
            if isinstance(row, dict):
                item_name = (row.get("test_item_name", "") or "").lower()
                test_result = row.get("test_result", "")
                try:
                    value = float(test_result)
                except (ValueError, TypeError):
                    continue
                
                if "pao2" in item_name or "po2" in item_name or "氧分压" in item_name:
                    if pao2 is None:
                        pao2 = value
                elif "fio2" in item_name or "吸入氧" in item_name:
                    if fio2 is None:
                        fio2 = value
        
        # 3. Get PEEP and compliance data
        # Check orders for ventilation settings
        vent_sql = f"""
            SELECT order_name, order_advice, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND is_valid = true
            AND (order_name ILIKE '%PEEP%' OR order_name ILIKE '%ventilat%'
                 OR order_name ILIKE '%呼吸机%' OR order_name ILIKE '%HFNC%'
                 OR order_name ILIKE '%high-flow%' OR order_name ILIKE '%高流量%'
                 OR order_advice ILIKE '%PEEP%' OR order_advice ILIKE '%compliance%'
                 OR order_advice ILIKE '%顺应性%')
            ORDER BY order_begin_time DESC
            LIMIT 5
        """
        vent_results = await query_db(manager, vent_sql)
        
        peep = None
        compliance = None
        on_mechanical_ventilation = False
        
        for row in vent_results:
            if isinstance(row, dict):
                order_name = (row.get("order_name", "") or "").lower()
                order_advice = (row.get("order_advice", "") or "").lower()
                
                # Check if on mechanical ventilation
                if any(term in order_name for term in ["ventilat", "呼吸机", "mechanical"]):
                    on_mechanical_ventilation = True
                
                # Try to extract PEEP from order advice or name
                peep_match = re.search(r'peep\s*(\d+(?:\.\d+)?)', order_name + " " + order_advice)
                if peep_match:
                    peep = float(peep_match.group(1))
                
                # Try to extract compliance
                comp_match = re.search(r'compliance\s*(\d+(?:\.\d+)?)', order_name + " " + order_advice)
                if comp_match:
                    compliance = float(comp_match.group(1))
        
        # 4. Calculate scores
        # Chest X-ray score
        cxr_score = score_chest_xray(cxr_findings, cxr_conclusion)
        
        # PaO2/FiO2 score
        pao2_fio2_ratio = None
        pao2_fio2_score = None
        if pao2 is not None and fio2 is not None:
            pao2_fio2_ratio, pao2_fio2_score = score_pao2_fio2(pao2, fio2)
        
        # PEEP score
        peep_score = score_peep(peep) if peep is not None else None
        
        # Compliance score
        compliance_score = score_compliance(compliance) if compliance is not None else None
        
        # 5. Calculate final score
        scores = []
        if cxr_score is not None:
            scores.append(cxr_score)
        if pao2_fio2_score is not None:
            scores.append(pao2_fio2_score)
        if peep_score is not None:
            scores.append(peep_score)
        if compliance_score is not None:
            scores.append(compliance_score)
        
        if scores:
            final_score = sum(scores) / len(scores)
        else:
            final_score = None
        
        # 6. Interpretation
        interpretation = interpret_murray(final_score) if final_score is not None else "Insufficient data"
        
        # 7. Output results
        result = {
            "patient_id": patient_id,
            "chest_xray": {
                "findings": cxr_findings[:200] if cxr_findings else "No chest X-ray found",
                "conclusion": cxr_conclusion[:200] if cxr_conclusion else "N/A",
                "score": cxr_score
            },
            "pao2_fio2": {
                "PaO2": pao2,
                "FiO2": fio2,
                "ratio": round(pao2_fio2_ratio, 2) if pao2_fio2_ratio else None,
                "score": pao2_fio2_score
            },
            "peep": {
                "value": peep,
                "score": peep_score,
                "note": "On mechanical ventilation" if on_mechanical_ventilation else ("Not on mechanical ventilation - PEEP not applicable" if peep is None else "")
            },
            "compliance": {
                "value": compliance,
                "score": compliance_score,
                "note": "On mechanical ventilation" if on_mechanical_ventilation else ("Not on mechanical ventilation - Compliance not applicable" if compliance is None else "")
            },
            "final_score": round(final_score, 2) if final_score is not None else None,
            "components_scored": len(scores),
            "interpretation": interpretation
        }
        
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result
        
    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Murray Score (Lung Injury Score) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    
    asyncio.run(calculate_murray_score(args.patient_id))


if __name__ == "__main__":
    main()