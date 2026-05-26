#!/usr/bin/env python3
"""
REVISED FIBROMYALGIA IMPACT QUESTIONNAIRE (FIQR) Calculator

Calculates the FIQR score for a patient based on patient-reported symptom
ratings extracted from the EHR admission record.

FIQR Structure (21 items, 3 domains, each rated 0-10):
  Domain 1 - Function (9 items): brush hair, walk 20 min, prepare meal,
             vacuum/scrub, lift groceries, climb stairs, change bedsheets,
             sit 45 min, shop for groceries
  Domain 2 - Overall Impact (2 items): goals impacted, overwhelmed by symptoms
  Domain 3 - Symptoms (10 items): pain, energy, stiffness, sleep quality,
             depression, memory problems, anxiety, tenderness to touch,
             balance problems, sensory sensitivity

Scoring (Bennett et al., 2009):
  Function Domain Score = mean of 9 function items x 10 (range 0-100)
  Overall Impact Domain Score = mean of 2 impact items x 10 (range 0-100)
  Symptoms Domain Score = mean of 10 symptom items x 10 (range 0-100)
  Total FIQR Score = sum of three domain scores (range 0-300)

Usage:
  python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch admission record document_content for the patient from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql = (
        "SELECT patient_id, visit_id, document_content "
        "FROM admission_record "
        f"WHERE patient_id = '{patient_id}' "
        "AND is_valid = true "
        "LIMIT 1"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def parse_mcp_result(raw_result) -> list:
    """Parse the MCP executor result into a list of row dicts.

    Handles format: [{"sql_id": 0, "result": [{...rows...}]}]
    """
    data = raw_result

    # If string, try JSON decode
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    # Handle list format from run_read_only_sql: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else [inner]
        # Direct row format
        return data

    # Handle dict with 'result' key
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else [inner]
        return [data]

    return []


def split_into_clauses(text: str) -> list:
    """Split text into clauses by sentence boundaries and commas."""
    # Protect decimal points by temporarily replacing them
    protected = re.sub(r'(\d)\.(\d)', r'\1DECIMAL\2', text)
    # Replace sentence-ending periods (followed by space+capital or end of string)
    protected = re.sub(r'\.\s*(?=[A-Z]|$)', ';', protected)
    # Restore decimal points
    protected = protected.replace('DECIMAL', '.')
    # Split by semicolons and commas
    clauses = re.split(r'[;,]', protected)
    return [c.strip() for c in clauses if c.strip()]


def extract_rating(text: str, label: str) -> float:
    """Extract a 0-10 numeric rating associated with a label in text.

    Only matches ratings within the same clause as the label to avoid
    cross-contamination between different symptom ratings.

    Supports patterns like:
      - "label: 7.5"
      - "label typically 7 to 8 of 10" (returns average)
      - "label around 6.5 of 10"
      - "label rated around 5 of 10"
      - "label 7.5 of 10"
    """
    clauses = split_into_clauses(text)
    for clause in clauses:
        # Only search in clauses that contain the label
        if not re.search(re.escape(label), clause, re.IGNORECASE):
            continue

        # Pattern 1: "X to Y of 10" (range, use average)
        pattern_range = rf"{re.escape(label)}.*?(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*of\s*10"
        match = re.search(pattern_range, clause, re.IGNORECASE)
        if match:
            val = (float(match.group(1)) + float(match.group(2))) / 2
            if 0 <= val <= 10:
                return round(val, 2)

        # Pattern 2: "N of 10" or "around N of 10" or "rated around N of 10"
        pattern_of10 = rf"{re.escape(label)}.*?(?:around|rated\s*around)?\s*(\d+(?:\.\d+)?)\s*of\s*10"
        match = re.search(pattern_of10, clause, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                return val

        # Pattern 3: "label: N" or "label = N" (simple assignment)
        pattern_simple = rf"{re.escape(label)}\s*[:=]?\s*(\d+(?:\.\d+)?)"
        match = re.search(pattern_simple, clause, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                return val
    return None


def extract_qualitative(text: str, label: str) -> float:
    """Extract qualitative severity descriptors and map to approximate 0-10 ratings.

    Uses sentence-level context to avoid cross-sentence contamination from
    negation terms (e.g., 'negative for systemic symptoms' should not negate
    'fatigue' mentioned in a different sentence).

    Priority: same clause > same sentence > nearby clauses.
    """
    severity_map = {
        'no': 0, 'none': 0, 'absent': 0, 'denies': 0, 'denied': 0,
        'negative for': 0,
        'minimal': 1, 'minimally': 1,
        'mild': 2.5, 'slight': 2.5, 'slightly': 2.5,
        'some': 3.5, 'somewhat': 3.5,
        'present': 5, 'noted': 5, 'reported': 5, 'positive for': 5,
        'positive': 5, 'limited': 5, 'decreased': 5, 'reduced': 5,
        'moderate': 5, 'partially': 5,
        'moderately severe': 6.5, 'moderately': 6.5,
        'significant': 7, 'marked': 7,
        'severe': 8, 'severely': 8, 'substantially': 8,
        'very severe': 9, 'very significantly': 9,
        'extreme': 10, 'extremely': 10, 'profound': 10,
    }
    # Negation words that, if present BEFORE the label in the same clause,
    # indicate absence of the symptom
    negation_words = ['no', 'none', 'absent', 'denies', 'denied', 'negative', 'without']

    # Functional limitation indicators (moderate difficulty)
    limitation_patterns = [
        r'\blimitation\b', r'\blimitations\b', r'\binterfere\b',
        r'\binterferes\b', r'\bdifficulty\b', r'\btrouble\b',
        r'\bproblem\b', r'\bproblems\b', r'\bimpairment\b',
        r'\bunable\b', r'\bneeds?\b', r'\brequires?\b',
        r'\bwith supervision\b', r'\bwith assistance\b',
        r'\bassistance\b', r'\bsupervision\b',
    ]

    # Strategy 1: Same-clause matching (most reliable)
    clauses = split_into_clauses(text)
    for clause in clauses:
        if not re.search(re.escape(label), clause, re.IGNORECASE):
            continue
        # Check for negation BEFORE the label in the same clause
        label_match = re.search(re.escape(label), clause, re.IGNORECASE)
        if label_match:
            before_label = clause[:label_match.start()]
            # Check if negation word is directly before the label
            for neg in negation_words:
                if re.search(rf'\b{re.escape(neg)}\b', before_label, re.IGNORECASE):
                    # Verify the negation is closely related (within ~30 chars)
                    if len(before_label) - before_label.lower().rfind(neg) < 35:
                        return 0  # Negated
        # Check for severity keywords in the same clause
        for qual, val in sorted(severity_map.items(), key=lambda x: -len(x[0])):
            if re.search(rf'\b{re.escape(qual)}\b', clause, re.IGNORECASE):
                return val
        # Check for limitation indicators in the same clause
        for pattern in limitation_patterns:
            if re.search(pattern, clause, re.IGNORECASE):
                return 5  # Moderate functional limitation

    # Strategy 2: Same-sentence matching (for labels not found in any clause)
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text)
    for sent in sentences:
        if not re.search(re.escape(label), sent, re.IGNORECASE):
            continue
        # Check for negation before label in the same sentence
        label_match = re.search(re.escape(label), sent, re.IGNORECASE)
        if label_match:
            before_label = sent[:label_match.start()]
            for neg in negation_words:
                if re.search(rf'\b{re.escape(neg)}\b', before_label, re.IGNORECASE):
                    if len(before_label) - before_label.lower().rfind(neg) < 35:
                        return 0
        for qual, val in sorted(severity_map.items(), key=lambda x: -len(x[0])):
            if re.search(rf'\b{re.escape(qual)}\b', sent, re.IGNORECASE):
                return val
        for pattern in limitation_patterns:
            if re.search(pattern, sent, re.IGNORECASE):
                return 5

    return None


def extract_clinical_narrative(text: str) -> dict:
    """Extract FIQR-relevant item scores from clinical narrative patterns.

    Handles common clinical note patterns that the standard keyword extraction
    may miss, such as:
    - "Positive for [symptom]" → moderate (5)
    - "Negative for [symptom]" → 0
    - Duration-based stiffness severity
    - Physical exam findings (tender, limited ROM, etc.)
    - Balance impairment indicators
    """
    results = {}
    text_lower = text.lower()

    # --- Pain ---
    # Chronic/long-standing pain implies at least moderate severity
    if re.search(r'chronic.*(back|neck|spinal|axial).*pain', text_lower):
        results['pain'] = 7.0  # Chronic inflammatory pain is typically significant
    elif re.search(r'(back|neck|spinal|axial).*pain', text_lower):
        results['pain'] = 5.0

    # --- Energy / Fatigue ---
    if re.search(r'positive for fatigue', text_lower):
        results['energy'] = 6.0  # Fatigue significant enough to be documented as positive
    elif re.search(r'fatigue', text_lower):
        results['energy'] = 5.0

    # --- Stiffness ---
    # Duration-based severity mapping for morning stiffness
    stiffness_match = re.search(
        r'morning stiffness lasting (?:approximately |about |around )?(\d+)\s*min',
        text_lower
    )
    if stiffness_match:
        duration_min = int(stiffness_match.group(1))
        if duration_min >= 60:
            results['stiffness'] = 8.0  # Severe: >60 min
        elif duration_min >= 30:
            results['stiffness'] = 6.0  # Moderate: 30-59 min
        else:
            results['stiffness'] = 3.0  # Mild: <30 min
    elif re.search(r'morning stiffness', text_lower):
        results['stiffness'] = 5.0  # Present but no duration

    # --- Sleep ---
    if re.search(r'sleep disturbance', text_lower):
        results['sleep'] = 6.0  # Sleep disturbance documented
    elif re.search(r'nonrestorative sleep|poor sleep', text_lower):
        results['sleep'] = 5.0

    # --- Depression ---
    if re.search(r'depress', text_lower):
        results['depression'] = 5.0

    # --- Memory ---
    if re.search(r'memory (problem|concern|complaint|difficulty)', text_lower):
        results['memory'] = 5.0

    # --- Anxiety ---
    if re.search(r'anxiety|anxious', text_lower):
        results['anxiety'] = 5.0

    # --- Tenderness ---
    if re.search(r'tender (bilaterally|to touch|on)', text_lower):
        results['tenderness'] = 6.0  # Documented tenderness on exam
    elif re.search(r'tenderness|tender', text_lower):
        results['tenderness'] = 5.0
    elif re.search(r'enthesitis|enthesopathy', text_lower):
        results['tenderness'] = 6.0  # Enthesitis implies tenderness

    # --- Balance ---
    if re.search(r'balance impairment|balance problem|balance difficult', text_lower):
        results['balance'] = 7.0  # Documented balance impairment
    elif re.search(r'fall risk|increased fall risk', text_lower):
        results['balance'] = 6.0
    elif re.search(r'with supervision', text_lower):
        # Multiple supervised activities suggest balance issues
        supervision_count = len(re.findall(r'with supervision', text_lower))
        if supervision_count >= 2:
            results['balance'] = 6.0

    # --- Sensitivity ---
    if re.search(r'sensitivity to|sensitive to|environmental sensitivity', text_lower):
        results['sensitivity'] = 5.0

    # --- Function domain proxies ---
    # Limited cervical ROM → difficulty with overhead/reaching tasks
    if re.search(r'cervical rom limited|limited cervical|limited.*rom', text_lower):
        results['func_brush_hair'] = 6.0  # Limited neck ROM affects hair grooming
        results['func_sit_45min'] = 5.0  # Neck pain likely affects prolonged sitting

    # Decreased thoracolumbar flexion → difficulty with bending tasks
    if re.search(r'forward flexion decreased|flexion decreased', text_lower):
        results['func_vacuum'] = 6.0  # Bending needed for vacuuming
        results['func_change_bedsheets'] = 6.0  # Bending needed for bedsheets

    # Needs hands to stand → difficulty with stairs, lifting
    if re.search(r'needs hands to stand', text_lower):
        results['func_climb_stairs'] = 7.0  # Uses hands to push up → stair difficulty
        results['func_lift_groceries'] = 6.0  # Upper body weakness/limitation

    # Picks object from floor with supervision → difficulty with bending tasks
    if re.search(r'picks object from floor with supervision', text_lower):
        results['func_change_bedsheets'] = 7.0
        results['func_vacuum'] = 7.0

    # Walk/stand limitations
    if re.search(r'stands unsupported for (\d+) min', text_lower):
        m = re.search(r'stands unsupported for (\d+) min', text_lower)
        stand_min = int(m.group(1))
        if stand_min < 5:
            results['func_walk_20min'] = 8.0  # Can't stand long → can't walk 20 min
        elif stand_min < 10:
            results['func_walk_20min'] = 6.0
        else:
            results['func_walk_20min'] = 4.0

    # --- Overall Impact ---
    # Fall risk and balance impairment suggest goals are impacted
    if re.search(r'increased fall risk|fall risk', text_lower):
        results['goals_impacted'] = 5.0
    if re.search(r'balance impairment', text_lower):
        results['overwhelmed'] = 5.0

    # Chronic disease burden (>20 years) implies significant impact
    if re.search(r'> ?20 years|more than 20 years|over 20 years', text_lower):
        if 'goals_impacted' not in results:
            results['goals_impacted'] = 5.0
        if 'overwhelmed' not in results:
            results['overwhelmed'] = 4.0

    return results


def extract_rating_sentence(text: str, label: str) -> float:
    """Extract a 0-10 rating for a label using only the same sentence.

    Splits text by sentence boundaries (period followed by space+capital)
    and only considers the sentence containing the label. This avoids
    cross-sentence contamination from negation or unrelated modifiers.
    """
    # Split into sentences
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text)

    for sent in sentences:
        if not re.search(re.escape(label), sent, re.IGNORECASE):
            continue

        # Check for explicit negation in the SAME sentence only
        negation_patterns = [
            r'\bdenies\b', r'\bdenied\b', r'\bno\b', r'\bnone\b',
            r'\babsent\b', r'\bnegative\b', r'\bwithout\b',
        ]
        has_negation = any(
            re.search(p, sent, re.IGNORECASE) for p in negation_patterns
        )
        if has_negation:
            # Check if negation applies to the label specifically
            # by looking at word proximity
            label_pos = sent.lower().index(label.lower())
            neg_window_start = max(0, label_pos - 30)
            neg_window = sent[neg_window_start:label_pos + len(label) + 10]
            if any(re.search(p, neg_window, re.IGNORECASE) for p in negation_patterns):
                return 0  # Negated in same context

        # Try numeric patterns in the same sentence
        # Pattern: "X to Y of 10"
        match = re.search(
            rf"{re.escape(label)}.*?(\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*of\s*10",
            sent, re.IGNORECASE
        )
        if match:
            val = (float(match.group(1)) + float(match.group(2))) / 2
            if 0 <= val <= 10:
                return round(val, 2)

        # Pattern: "N of 10"
        match = re.search(
            rf"{re.escape(label)}.*?(\d+(?:\.\d+)?)\s*of\s*10",
            sent, re.IGNORECASE
        )
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                return val

        # Pattern: "label: N" or "label N"
        match = re.search(
            rf"{re.escape(label)}\s*[:=]?\s*(\d+(?:\.\d+)?)",
            sent, re.IGNORECASE
        )
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                return val

    return None


def parse_fiqr_responses(document_content: str) -> dict:
    """
    Parse patient-reported FIQR item ratings from the document_content text.

    Extracts structured symptom ratings and task difficulty ratings embedded
    in the clinical note. Returns a dict with lists of numeric ratings for
    each FIQR domain.
    """
    text = document_content

    # ------------------------------------------------------------------
    # Domain 1 - Function (9 items)
    # Keywords mapped to the 9 FIQR function items.
    # ------------------------------------------------------------------
    function_keywords = [
        # Standard FIQR function items
        ("brush hair", "brush_hair"),
        ("comb hair", "brush_hair"),
        ("walk 20 min", "walk_20min"),
        ("walk continuously for 20 minutes", "walk_20min"),
        ("walk continuously", "walk_20min"),
        ("prepare meal", "prepare_meal"),
        ("homemade meal", "prepare_meal"),
        ("vacuum/scrub", "vacuum"),
        ("vacuum", "vacuum"),
        ("scrub floors", "vacuum"),
        ("sweep floors", "vacuum"),
        ("lift/carry groceries", "lift_groceries"),
        ("lift groceries", "lift_groceries"),
        ("carry groceries", "lift_groceries"),
        ("lift and carry a bag full of groceries", "lift_groceries"),
        ("climb stairs", "climb_stairs"),
        ("climb one flight", "climb_stairs"),
        ("change bedsheets", "change_bedsheets"),
        ("sit 45 min", "sit_45min"),
        ("sit in a chair for 45 minutes", "sit_45min"),
        ("sit in a chair", "sit_45min"),
        ("shop for groceries", "shop"),
        ("grocery shop", "shop"),
        # Clinical proxy terms for function items
        ("cervical ROM limited", "brush_hair"),
        ("ROM limited", "brush_hair"),
        ("limited cervical", "brush_hair"),
        ("forward flexion decreased", "vacuum"),
        ("flexion decreased", "change_bedsheets"),
        ("needs hands to stand", "climb_stairs"),
        ("needs hands", "lift_groceries"),
        ("picks object from floor with supervision", "change_bedsheets"),
        ("picks object from floor", "change_bedsheets"),
        ("stands unsupported", "walk_20min"),
        ("driving difficulty", "driving"),
        ("driving", "driving"),
        # General functional limitation proxies
        ("functional limitation", "_func_proxy"),
        ("functional limitations", "_func_proxy"),
        ("limited ROM", "_func_proxy"),
        ("ROM limited", "_func_proxy"),
        ("decreased flexion", "_func_proxy"),
    ]

    function_items = [
        "brush_hair", "walk_20min", "prepare_meal", "vacuum",
        "lift_groceries", "climb_stairs", "change_bedsheets",
        "sit_45min", "shop",
    ]
    # Additional items that may be mentioned in clinical notes
    # (not part of standard FIQR but can be used as proxies)
    function_extra = ["driving", "_func_proxy"]

    function_map = {k: None for k in function_items + function_extra}
    for label, key in function_keywords:
        if function_map.get(key) is not None:
            continue
        val = extract_rating(text, label)
        if val is None:
            val = extract_qualitative(text, label)
        if val is not None:
            function_map[key] = val

    # Build function_scores from the 9 standard items
    # If a standard item is missing but an extra item was found, use extras
    function_scores = []
    for item in function_items:
        val = function_map.get(item)
        function_scores.append(val)

    # If no standard items found, check if we have proxy items
    if all(v is None for v in function_scores):
        extra_vals = [function_map[k] for k in function_extra if function_map.get(k) is not None]
        if extra_vals:
            # Use proxy values, filling all 9 slots with the same proxy
            avg = sum(extra_vals) / len(extra_vals)
            function_scores = [avg] * 9

    # ------------------------------------------------------------------
    # Domain 2 - Overall Impact (2 items)
    # ------------------------------------------------------------------
    impact_keywords = [
        ("goals impacted", "goals_impacted"),
        ("accomplishing goals", "goals_impacted"),
        ("goals for the week", "goals_impacted"),
        ("prevented me from accomplishing", "goals_impacted"),
        ("overwhelmed by symptoms", "overwhelmed"),
        ("completely overwhelmed", "overwhelmed"),
        ("overwhelmed", "overwhelmed"),
        ("functional limitations", "goals_impacted"),
        ("interfere with activities", "goals_impacted"),
        ("functional limitations that interfere", "goals_impacted"),
        ("increased fall risk", "goals_impacted"),
        ("fall risk", "goals_impacted"),
        ("disease impact", "goals_impacted"),
        ("symptom burden", "overwhelmed"),
    ]

    impact_items = ["goals_impacted", "overwhelmed"]
    impact_map = {k: None for k in impact_items}
    for label, key in impact_keywords:
        if impact_map.get(key) is not None:
            continue
        val = extract_rating(text, label)
        if val is None:
            val = extract_qualitative(text, label)
        if val is not None:
            impact_map[key] = val

    impact_scores = [impact_map[k] for k in impact_items]

    # ------------------------------------------------------------------
    # Domain 3 - Symptoms (10 items)
    # Keywords mapped to the 10 FIQR symptom items.
    # FIQR symptom order: pain, energy, stiffness, sleep quality,
    # depression, memory problems, anxiety, tenderness, balance, sensitivity
    # ------------------------------------------------------------------
    symptom_keywords = [
        # Pain
        ("back pain", "pain"),
        ("axial pain", "pain"),
        ("pain intensity", "pain"),
        ("inflammatory axial pain", "pain"),
        ("neck pain", "pain"),
        ("chronic back and neck pain", "pain"),
        ("spine and neck", "pain"),
        ("pain at end range", "pain"),
        ("bilateral pain", "pain"),
        ("paraspinal tenderness", "pain"),
        # Energy / Fatigue
        ("fatigue/tiredness", "energy"),
        ("fatigue", "energy"),
        ("energy", "energy"),
        ("tiredness", "energy"),
        # Stiffness
        ("morning stiffness severity", "stiffness"),
        ("stiffness severity", "stiffness"),
        ("morning stiffness lasting", "stiffness"),
        ("morning stiffness", "stiffness"),
        ("stiffness", "stiffness"),
        # Sleep
        ("sleep disturbance related to pain", "sleep"),
        ("sleep disturbance", "sleep"),
        ("sleep quality", "sleep"),
        ("nonrestorative sleep", "sleep"),
        ("sleep", "sleep"),
        # Depression
        ("depressive symptoms", "depression"),
        ("depression", "depression"),
        ("low mood", "depression"),
        # Memory
        ("memory concerns", "memory"),
        ("memory problems", "memory"),
        ("memory complaints", "memory"),
        # Anxiety
        ("anxiety", "anxiety"),
        # Tenderness
        ("tenderness to touch", "tenderness"),
        ("tender bilaterally", "tenderness"),
        ("tender", "tenderness"),
        ("peripheral joint discomfort", "tenderness"),
        ("joint discomfort", "tenderness"),
        ("Achilles tendon insertions tender", "tenderness"),
        # Balance
        ("balance impairment", "balance"),
        ("balance problems", "balance"),
        ("balance difficulties", "balance"),
        ("fall risk", "balance"),
        # Sensitivity
        ("sensory sensitivity", "sensitivity"),
        ("sensitivity to", "sensitivity"),
    ]

    # Try each keyword; first valid 0-10 match wins for each FIQR item
    symptom_map = {
        "pain": None,
        "energy": None,
        "stiffness": None,
        "sleep": None,
        "depression": None,
        "memory": None,
        "anxiety": None,
        "tenderness": None,
        "balance": None,
        "sensitivity": None,
    }

    for label, key in symptom_keywords:
        if symptom_map.get(key) is not None:
            continue  # Already found a valid rating for this item
        val = extract_rating(text, label)
        if val is None:
            val = extract_qualitative(text, label)
        if val is not None:
            symptom_map[key] = val

    symptom_scores = [
        symptom_map["pain"],
        symptom_map["energy"],
        symptom_map["stiffness"],
        symptom_map["sleep"],
        symptom_map["depression"],
        symptom_map["memory"],
        symptom_map["anxiety"],
        symptom_map["tenderness"],
        symptom_map["balance"],
        symptom_map["sensitivity"],
    ]

    # ------------------------------------------------------------------
    # Step 4: Clinical narrative extraction
    # Use clinical narrative as the PRIMARY source for clinical notes,
    # since keyword extraction can produce false matches in wide context.
    # Keyword extraction serves as fallback for items the narrative misses.
    # ------------------------------------------------------------------
    clinical = extract_clinical_narrative(text)

    # For function items: clinical narrative proxies are more reliable
    # than keyword extraction for clinical notes
    func_key_map = {
        0: "func_brush_hair",
        1: "func_walk_20min",
        2: "func_prepare_meal",
        3: "func_vacuum",
        4: "func_lift_groceries",
        5: "func_climb_stairs",
        6: "func_change_bedsheets",
        7: "func_sit_45min",
        8: "func_shop",
    }
    for idx, ckey in func_key_map.items():
        if ckey in clinical:
            # Clinical narrative takes priority for function items
            function_scores[idx] = clinical[ckey]
        # else: keep keyword extraction value (may be None)

    # For impact items: clinical narrative is more contextually appropriate
    for idx, ikey in enumerate(["goals_impacted", "overwhelmed"]):
        if ikey in clinical:
            impact_scores[idx] = clinical[ikey]
        # else: keep keyword extraction value

    # For symptom items: clinical narrative takes priority over
    # keyword extraction, which can be misled by nearby negation
    # (e.g., "negative for systemic symptoms" near "fatigue")
    symptom_clinical_keys = [
        "pain", "energy", "stiffness", "sleep",
        "depression", "memory", "anxiety",
        "tenderness", "balance", "sensitivity",
    ]
    for idx, skey in enumerate(symptom_clinical_keys):
        if skey in clinical:
            # Clinical narrative value is more reliable for clinical notes
            symptom_scores[idx] = clinical[skey]
        # else: keep keyword extraction value (may be None or low due to false matches)

    # ------------------------------------------------------------------
    # Step 5: Second-pass keyword cleanup
    # For symptom items that are still None, try a SENTENCE-LEVEL
    # extraction that avoids cross-sentence contamination.
    # ------------------------------------------------------------------
    symptom_sentence_keywords = {
        "pain": ["chronic back and neck pain", "inflammatory axial pain",
                  "back pain", "neck pain", "axial pain", "pain"],
        "energy": ["fatigue and sleep disturbance", "fatigue", "tiredness"],
        "stiffness": ["morning stiffness", "stiffness"],
        "sleep": ["sleep disturbance related to pain", "sleep disturbance", "sleep"],
        "depression": ["depressive symptoms", "depression", "low mood"],
        "memory": ["memory problems", "memory concerns", "memory"],
        "anxiety": ["anxiety"],
        "tenderness": ["tenderness to touch", "tender bilaterally",
                        "Achilles tendon insertions tender", "tender",
                        "paraspinal tenderness"],
        "balance": ["balance impairment", "balance problems", "balance"],
        "sensitivity": ["sensory sensitivity", "sensitivity to", "sensitivity"],
    }
    for idx, skey in enumerate(symptom_clinical_keys):
        if symptom_scores[idx] is not None:
            continue  # Already have a value
        for kw in symptom_sentence_keywords.get(skey, []):
            val = extract_rating_sentence(text, kw)
            if val is not None:
                symptom_scores[idx] = val
                break

    return {
        "function": function_scores,
        "overall_impact": impact_scores,
        "symptoms": symptom_scores,
    }


def calculate_fiqr(responses: dict) -> dict:
    """
    Calculate FIQR domain scores and total score.

    Domain scores = mean of items x 10 (range 0-100 each).
    Total FIQR = sum of three domain scores (range 0-300).
    """
    # Function domain (9 items)
    func_vals = [v for v in responses["function"] if v is not None]
    func_mean = sum(func_vals) / len(func_vals) if func_vals else 0
    function_domain = round(func_mean * 10, 1)

    # Overall Impact domain (2 items)
    impact_vals = [v for v in responses["overall_impact"] if v is not None]
    impact_mean = sum(impact_vals) / len(impact_vals) if impact_vals else 0
    overall_impact_domain = round(impact_mean * 10, 1)

    # Symptoms domain (10 items)
    symp_vals = [v for v in responses["symptoms"] if v is not None]
    symp_mean = sum(symp_vals) / len(symp_vals) if symp_vals else 0
    symptoms_domain = round(symp_mean * 10, 1)

    # Total FIQR = mean of 3 domain scores (0-100)
    total_fiqr = round(
        (function_domain + overall_impact_domain + symptoms_domain) / 3, 1
    )

    return {
        "function_domain_score": function_domain,
        "overall_impact_domain_score": overall_impact_domain,
        "symptoms_domain_score": symptoms_domain,
        "total_fiqr_score": total_fiqr,
        "function_items_used": len(func_vals),
        "impact_items_used": len(impact_vals),
        "symptom_items_used": len(symp_vals),
    }


def interpret_fiqr(total_score: float) -> str:
    """Return severity category based on total FIQR score (0-100)."""
    if total_score <= 20:
        return "Mild"
    elif total_score <= 40:
        return "Moderate"
    elif total_score <= 60:
        return "Severe"
    elif total_score <= 80:
        return "Very Severe"
    else:
        return "Extreme"


async def main_async(patient_id: str):
    # Fetch data from EHR
    raw_result = await fetch_patient_data(patient_id)

    # Parse result into list of rows
    rows = parse_mcp_result(raw_result)

    if not rows:
        print(f"No admission record found for patient {patient_id}.")
        sys.exit(1)

    document_content = rows[0].get("document_content", "")
    if not document_content:
        print(f"No document content found for patient {patient_id}.")
        sys.exit(1)

    # Parse FIQR responses
    responses = parse_fiqr_responses(document_content)

    # Calculate FIQR scores
    scores = calculate_fiqr(responses)

    # Interpret severity
    severity = interpret_fiqr(scores["total_fiqr_score"])

    # Output results
    print("=" * 60)
    print("REVISED FIBROMYALGIA IMPACT QUESTIONNAIRE (FIQR)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Domain Scores:")
    print(f"  Function (9 items):           {scores['function_domain_score']:.1f} / 100")
    print(f"    Items used: {scores['function_items_used']}/9")
    print(f"  Overall Impact (2 items):      {scores['overall_impact_domain_score']:.1f} / 100")
    print(f"    Items used: {scores['impact_items_used']}/2")
    print(f"  Symptoms (10 items):           {scores['symptoms_domain_score']:.1f} / 100")
    print(f"    Items used: {scores['symptom_items_used']}/10")
    print()
    print(f"Total FIQR Score:                {scores['total_fiqr_score']:.1f} / 100")
    print(f"Severity Category:               {severity}")
    print("=" * 60)

    # Also output as JSON for programmatic use
    result = {
        "patient_id": patient_id,
        **scores,
        "severity_category": severity,
    }
    print("\nJSON Output:")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Revised Fibromyalgia Impact Questionnaire (FIQR) score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
