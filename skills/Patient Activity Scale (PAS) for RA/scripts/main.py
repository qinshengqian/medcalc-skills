#!/usr/bin/env python3
"""
Patient Activity Scale (PAS) for RA Calculator

Calculates the PAS score based on:
1. HAQ Disability Index (derived from clinical narrative)
2. Pain VAS (0-10)
3. Patient Global Assessment VAS (0-10)

Formula: PAS = (HAQ × 3.33 + Pain VAS + PtGA VAS) / 3

Disease Activity Categories:
- Remission: 0.00-0.25
- Low/Minimal: 0.26-3.70
- Moderate: 3.71 to <8.0
- High/Severe: 8.00-10.00
"""

import argparse
import asyncio
import json
import re
import os
import sys
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> str:
    """Query the EHR database for patient data needed for PAS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT document_content, present_illness, physical_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 1
                """
            }
        )

        await manager.cleanup()
        # Convert result to string
        if isinstance(result, str):
            return result
        return json.dumps(result)
    except Exception as e:
        try:
            await manager.cleanup()
        except:
            pass
        return json.dumps({"error": str(e)})


def parse_sql_result(raw_text: str) -> list:
    """Parse the SQL query result from MCP output."""
    try:
        data = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return []
    
    # Handle nested result structures from MCP
    # The structure is typically: [{"sql_id": 0, "result": [{...actual data...}]}]
    if isinstance(data, dict):
        if 'result' in data:
            inner = data['result']
            if isinstance(inner, str):
                try:
                    data = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            else:
                data = inner
    
    if isinstance(data, list):
        # Check if the list contains sql_id/result structure
        if len(data) > 0 and isinstance(data[0], dict) and 'result' in data[0]:
            # Unwrap the nested result
            actual_rows = []
            for item in data:
                if isinstance(item, dict) and 'result' in item:
                    inner = item['result']
                    if isinstance(inner, list):
                        actual_rows.extend(inner)
                    elif isinstance(inner, dict):
                        actual_rows.append(inner)
                    else:
                        actual_rows.append(item)
                else:
                    actual_rows.append(item)
            return actual_rows
        return data
    
    return []


def extract_text_from_result(rows: list) -> str:
    """Extract combined text from SQL result rows."""
    combined = []
    for row in rows:
        if isinstance(row, dict):
            for key in ['document_content', 'present_illness', 'physical_examination']:
                val = row.get(key, '') or ''
                if val:
                    combined.append(str(val))
        elif isinstance(row, str):
            combined.append(row)
    return ' '.join(combined)


def parse_haq_from_narrative(text: str) -> tuple:
    """
    Parse the HAQ Disability Index categories from clinical narrative.
    
    HAQ categories and their items:
    1. Dressing and Grooming: self-dress (shoelaces/buttons), shampoo hair
    2. Arising: stand up from straight chair, get in/out of bed
    3. Eating: cut meat, lift cup, open milk carton
    4. Walking: walk outdoors flat ground, climb 5 steps
    5. Hygiene: wash/dry body, tub bath, get on/off toilet
    6. Reaching: reach 5-lb object overhead, bend down pick up clothing
    7. Gripping: open car doors, open jars, turn faucets
    8. Other Activities: run errands/shop, get in/out of car, do chores
    
    Scores: 0=without difficulty, 1=some difficulty, 2=much difficulty, 3=unable
    """
    text_lower = text.lower()
    
    category_scores = {}
    
    # Keywords for each HAQ category
    category_keywords = {
        'dressing_grooming': ['dress', 'groom', 'shampoo', 'shoelace', 'button'],
        'arising': ['arising', 'stand up from', 'standing from', 'chair', 'get in and out of bed', 'getting in and out of bed'],
        'eating': ['eat', 'cut meat', 'lift a full cup', 'lift cup', 'open milk carton', 'milk carton'],
        'walking': ['walk', 'climb', 'stairs', 'steps', 'flat ground'],
        'hygiene': ['hygiene', 'wash', 'dry body', 'tub bath', 'toilet'],
        'reaching': ['reach', 'overhead', 'bend down', 'pick up'],
        'gripping': ['grip', 'open car door', 'jar', 'faucet', 'turn faucet'],
        'other_activities': ['errand', 'shop', 'chores', 'vacuum', 'yard work', 'outdoor', 'heavy']
    }
    
    # Find all functional difficulty mentions with context
    # Pattern: look for difficulty level near category keywords
    
    # Split text into sentences for context-aware parsing
    sentences = re.split(r'[.;]', text_lower)
    
    for category, keywords in category_keywords.items():
        best_score = 0
        for sentence in sentences:
            has_keyword = any(kw in sentence for kw in keywords)
            if not has_keyword:
                continue
            
            # Determine difficulty level in this sentence
            # Note: check 'no difficulty' first, then specific difficulty levels
            # Use word boundary for 'difficult' to avoid matching inside 'difficulty'
            if 'no difficulty' in sentence:
                best_score = max(best_score, 0)
            elif 'unable' in sentence or 'cannot' in sentence:
                best_score = max(best_score, 3)
            elif 'much difficulty' in sentence:
                best_score = max(best_score, 2)
            elif 'some difficulty' in sentence:
                best_score = max(best_score, 1)
            elif re.search(r'\bdifficult\b', sentence) and 'difficulty' not in sentence:
                # 'difficult' as a standalone word (not part of 'difficulty')
                # In clinical context, standalone 'difficult' typically implies moderate impairment
                best_score = max(best_score, 2)
        
        category_scores[category] = best_score
    
    # Check for aids/devices and help from others
    uses_aids = False
    needs_help = False
    
    if re.search(r'(uses?|using)\s+(assistive|aid|device|cane|walker|crutch|wheelchair)', text_lower):
        uses_aids = True
    if re.search(r'no\s+(assistive|aid|device)', text_lower):
        uses_aids = False
    if re.search(r'(needs?|requires?)\s+(help|assistance)', text_lower):
        needs_help = True
    if re.search(r'independent.*activities of daily living', text_lower):
        needs_help = False
        uses_aids = False
    
    return category_scores, uses_aids, needs_help


def parse_vas_scores(text: str) -> dict:
    """Parse Pain VAS and Patient Global Assessment from clinical narrative."""
    pain_vas = None
    ptga_vas = None
    
    text_lower = text.lower()
    
    # Pain patterns - more flexible matching
    pain_patterns = [
        r'pain\s+(\d+(?:\.\d+)?)\s*/\s*10',
        r'pain\s+(?:is\s+)?(\d+(?:\.\d+)?)/10',
        r'pain\s+(?:of\s+)?(\d+(?:\.\d+)?)\s+out\s+of\s+10',
        r'pain\s+(?:score|rating|level)?\s*(?::|is|=)?\s*(\d+(?:\.\d+)?)',
    ]
    
    for pattern in pain_patterns:
        match = re.search(pattern, text_lower)
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                pain_vas = val
                break
    
    # Patient Global Assessment patterns - more flexible
    global_patterns = [
        r'patient\s+global\s*(?:health|assessment)?\s*(\d+(?:\.\d+)?)/10',
        r'patient\s+global\s*(?:health|assessment)?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        r'global\s+(?:health|assessment)?\s*(\d+(?:\.\d+)?)/10',
        r'overall\s+health\s*(?:rating|score)?\s*(\d+(?:\.\d+)?)/10',
        r'health\s+rating\s*(\d+(?:\.\d+)?)/10',
        r'global\s+(\d+(?:\.\d+)?)/10',
    ]
    
    for pattern in global_patterns:
        match = re.search(pattern, text_lower)
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                ptga_vas = val
                break
    
    return {'pain_vas': pain_vas, 'ptga_vas': ptga_vas}


def calculate_haq(category_scores: dict, uses_aids: bool = False, needs_help: bool = False) -> float:
    """Calculate the HAQ Disability Index from category scores."""
    scores = list(category_scores.values())
    
    # Adjust for aids and help - minimum score of 2 for categories using aids/help
    if uses_aids or needs_help:
        scores = [max(s, 2) for s in scores]
    
    haq_di = sum(scores) / len(scores)
    return round(haq_di, 2)


def calculate_pas(haq: float, pain_vas: float, ptga_vas: float) -> float:
    """Calculate the PAS score."""
    pas = (haq * 3.33 + pain_vas + ptga_vas) / 3
    return round(pas, 2)


def interpret_pas(pas: float) -> str:
    """Interpret the PAS score into disease activity category."""
    if pas <= 0.25:
        return "Remission"
    elif pas <= 3.70:
        return "Low/Minimal Disease Activity"
    elif pas < 8.0:
        return "Moderate Disease Activity"
    else:
        return "High/Severe Disease Activity"


async def main_async(patient_id: str):
    """Main async function to calculate PAS for a patient."""
    # Query patient data
    raw_result = await query_patient_data(patient_id)
    
    # Parse SQL result
    rows = parse_sql_result(raw_result)
    
    if not rows:
        print(json.dumps({"error": "No patient data found"}))
        return
    
    # Extract text from result
    combined_text = extract_text_from_result(rows)
    
    if not combined_text.strip():
        print(json.dumps({"error": "No clinical narrative found in patient data"}))
        return
    
    # Parse HAQ categories
    category_scores, uses_aids, needs_help = parse_haq_from_narrative(combined_text)
    
    # Parse VAS scores
    vas_scores = parse_vas_scores(combined_text)
    pain_vas = vas_scores['pain_vas']
    ptga_vas = vas_scores['ptga_vas']
    
    # Calculate HAQ-DI
    haq_di = calculate_haq(category_scores, uses_aids, needs_help)
    
    # Calculate PAS
    if pain_vas is not None and ptga_vas is not None:
        pas_score = calculate_pas(haq_di, pain_vas, ptga_vas)
        disease_activity = interpret_pas(pas_score)
    else:
        pas_score = None
        disease_activity = "Cannot calculate - missing VAS scores"
    
    # Output results
    result = {
        "patient_id": patient_id,
        "haq_di": haq_di,
        "haq_category_scores": category_scores,
        "uses_aids": uses_aids,
        "needs_help": needs_help,
        "pain_vas": pain_vas,
        "ptga_vas": ptga_vas,
        "pas_score": pas_score,
        "disease_activity": disease_activity,
        "formula": "PAS = (HAQ × 3.33 + Pain VAS + PtGA VAS) / 3",
        "calculation_detail": f"({haq_di} × 3.33 + {pain_vas} + {ptga_vas}) / 3 = {pas_score}" if pas_score is not None else None
    }
    
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Calculate Patient Activity Scale (PAS) for RA")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()
    
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
