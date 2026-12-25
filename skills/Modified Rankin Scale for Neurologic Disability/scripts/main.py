#!/usr/bin/env python3
"""
Modified Rankin Scale (mRS) for Neurologic Disability Calculator

Determines both pre-stroke baseline and current mRS scores based on
documented functional status from the patient's EHR admission records.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient baseline functional status from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql_query = f"""
    SELECT
        patient_id,
        patient_name,
        chief_complaints,
        present_illness,
        past_medical_history,
        personal_history,
        document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()
    return result


def parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of row dicts."""
    data = result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    rows = []

    if isinstance(data, list):
        if len(data) > 0 and isinstance(data[0], dict):
            if "result" in data[0] and isinstance(data[0]["result"], list):
                rows = data[0]["result"]
            elif "patient_id" in data[0]:
                rows = data
            else:
                for item in data:
                    if isinstance(item, dict) and "result" in item:
                        inner = item["result"]
                        if isinstance(inner, list):
                            rows.extend(inner)
                        elif isinstance(inner, str):
                            try:
                                rows.extend(json.loads(inner))
                            except json.JSONDecodeError:
                                pass
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, list):
                if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    rows = inner[0]["result"]
                else:
                    rows = inner
            elif isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list) and len(parsed) > 0:
                        if isinstance(parsed[0], dict) and "result" in parsed[0]:
                            rows = parsed[0]["result"]
                        else:
                            rows = parsed
                except json.JSONDecodeError:
                    pass

    return rows


def get_mrs_categories():
    return {
        0: "No symptoms; fully independent in all activities of daily living",
        1: "No significant disability despite symptoms; able to carry out all usual duties and activities",
        2: "Slight disability; unable to carry out all previous activities but able to look after own affairs without assistance",
        3: "Moderate disability; requiring some help but able to walk without assistance",
        4: "Moderately severe disability; unable to walk without assistance and unable to attend to own bodily needs without assistance",
        5: "Severe disability; bedridden, incontinent, requiring constant nursing care and attention",
        6: "Dead"
    }


def get_mrs_patterns():
    return [
        (6, [r'expired', r'deceased', r'pronounced dead',
              r'code blue.*no ros', r'no return of spontaneous circulation']),
        (5, [r'bedbound', r'bedridden', r'bed.bound',
              r'incontinent', r'constant nursing care',
              r'total.ly depend', r'completely depend',
              r'requiring constant care',
              r'unable to (walk|move|ambulate|sit)',
              r'paraplegi', r'quadriplegi', r'tetraplegi',
              r'persistent vegetative',
              r'nursing.home.*(bedridden|bedbound|total)',
              r'(?<!moderately )severe disability']),
        (4, [r'moderately severe disability',
              r'unable to walk without assistance',
              r'unable to attend to (own )?bodily needs',
              r'requires assistance with (activities of daily living|adls|basic|ambulation|bodily)',
              r'needs assistance with (ambulation|bodily|mobility)',
              r'unable to ambulate without assistance',
              r'wheelchair.bound',
              r'needs (significant|substantial) assistance',
              r'requires (help|assistance) with (feeding|dressing|toileting|hygiene)',
              r'unable to (perform|complete) (any|basic|most) (adl|activities of daily living)',
              r'partial.ly depend',
              r'ambulate with (significant|substantial) assistance',
              r'(cannot|unable to) ambulate independently']),
        (3, [r'requires some help',
              r'(?<!moderately )moderate disability',
              r'needs (some|minimal) assistance with (adl|activities of daily living)',
              r'assisted living',
              r'requires (some|occasional|minimal) help',
              r'can walk (with|but needs).*(assistance|help|aid|walker|cane)',
              r'needs help with (some|basic|daily) (tasks|activities)',
              r'(some|partial) independence',
              r'(limited|decreased) independence']),
        (2, [r'slight disability',
              r'unable to carry out all previous activities',
              r'able to look after (own|his|her) (affairs|needs) without assistance',
              r'restricted (in|from) (some|certain) activities',
              r'some limitation',
              r'limitation in (some|certain|previous) activities',
              r'requires no assistance but cannot do all previous activities',
              r'independent with (some|minor) limitations',
              r'independent in basic adl but not all previous activities',
              r'independent in basic activities',
              r'independent in basic (adl|activities of daily living|self.care)',
              r'mild (weakness|deficit|impairment|hemiparesis).*(independent|self.care)',
              r'(independent|self.care).*(but|however|with).*(mild|limitation|impairment|weakness)',
              r'residual (weakness|aphasia|deficit|impairment).*(independent|basic)',
              r'persistent.*(impairment|weakness|aphasia).*(independent|basic)']),
        (1, [r'no significant disability',
              r'able to carry out all usual duties',
              r'symptoms? but (still )?(independent|fully functional)',
              r'(independent|functional) despite symptoms',
              r'minor symptoms?.*independent',
              r'independent with minor symptoms',
              r'prior (stroke|tia|neurologic).*(independent|no disability)']),
        (0, [r'baseline independent',
              r'fully independent',
              r'independent in (all )?activities of daily living',
              r'independent in adl',
              r'independently in (all )?(daily )?activities',
              r'no prior (disability|symptoms|deficits|limitations)',
              r'lives independently',
              r'no (functional|neurologic|cognitive) deficits?',
              r'no pre.?existing (disability|impairment)',
              r'ambulatory and independent',
              r'completely independent',
              r'self.care independent',
              r'independent in self.care',
              r'living independently',
              r'independent in all daily',
              r'baseline.*independent',
              r'independent.*(activities of daily living|adl)']),
    ]


def get_deficit_based_patterns():
    """Patterns that detect severe neurological deficits indicating high mRS."""
    return [
        # mRS 5: Severe deficits - bedridden, incontinent, constant nursing care
        (5, [r'0/5.*0/5',                          # multiple limbs 0/5
             r'dense hemiplegia',
             r'complete (hemipar|paralys)',
             r'locked.in',
             r'coma',
             r'stupor',
             r'non.communicative aphasia',
             r'dense.*(hemipleg|paralys)',          # dense paralysis/hemiplegia
             r'global aphasia',
             r'total.?ly (depend|assist|care)',
             r'bedridden',
             r'constant nursing care',
             r'requires constant (care|attention|nursing)']),
        # mRS 4: Moderately severe disability - unable to walk & attend to bodily needs
        (4, [r'(0|1)/5.*hemip',                     # 0-1/5 strength with hemip
             r'hemiplegia',
             r'severe (hemiparesis|aphasia|weakness)',
             r'(global|severe expressive and receptive) aphasia',
             r'flaccid (hemipar|paralys|arm|leg)',
             r'0/5.*(right|left) (arm|leg)',       # dense limb weakness
             r'unable to (speak|communicate|walk|ambulate|swallow)',
             r'(?<!moderately )severe disability',
             r'dense.*(hemip|weakness|paresis)',    # dense hemiparesis/weakness
             r'severe.*(language|speech) (impairment|difficulty|deficit)',  # severe language impairment
             r'severe difficulty speak',            # severe difficulty speaking
             r'(expressive and receptive|global).*(language|aphasia|impairment)',  # global language impairment
             r'(0|1)/5.*strength',                  # 0-1/5 strength documented
             r'swallow.*(fail|not pass|screen positive|not passed)',  # failed swallow screen
             r'not passed.*swallow',
             r'npo.*swallow|swallow.*npo',          # NPO pending swallow
             r'(?<!not )passed?.*swallow']),
        # mRS 3: Moderate deficits - some help needed but can walk
        (3, [r'hemiparesis',
             r'(?<!severe )aphasia',
             r'facial (droop|weakness)',
             r'homonymous hemianopia',
             r'gaze (preference|deviation)',
             r'dysarthria',
             r'sensory loss',
             r'right.sided weakness',
             r'language impairment',
             r'difficulty speak']),
    ]


def determine_mrs_score(clinical_text: str, use_deficit_patterns: bool = False) -> dict:
    """
    Determine mRS score based on clinical text.
    If use_deficit_patterns is True, also check deficit-based patterns
    for acute neurological findings.
    """
    text = clinical_text.lower()
    mrs_categories = get_mrs_categories()
    mrs_patterns = get_mrs_patterns()

    # First try explicit disability/functional status patterns
    for score, patterns in mrs_patterns:
        for pattern in patterns:
            if re.search(pattern, text):
                return {
                    "mrs_score": score,
                    "mrs_category": mrs_categories[score],
                    "matched_pattern": pattern,
                    "confidence": "high" if score in [0, 5, 6] else "moderate"
                }

    # If no explicit pattern matched and deficit patterns requested, try those
    if use_deficit_patterns:
        deficit_patterns = get_deficit_based_patterns()

        # First, count severe deficit indicators for multi-deficit scoring
        severe_indicators = {
            'aphasia': bool(re.search(r'(severe )?(expressive and receptive |global |receptive |expressive )?(aphasia|language impairment)', text)),
            'dense_arm_weakness': bool(re.search(r'(0/5|flaccid|paralysis).*(arm|upper)', text)),
            'hemianopia': bool(re.search(r'(homonymous )?hemianopia|visual field (cut|loss|deficit)', text)),
            'gaze_deviation': bool(re.search(r'gaze (preference|deviation)', text)),
            'facial_weakness': bool(re.search(r'(facial droop|facial weakness|lower facial)', text)),
            'sensory_loss': bool(re.search(r'sensory loss|hypesthesia', text)),
            'hemiplegia': bool(re.search(r'hemipleg|flaccid|0/5.*(arm|leg)|arm.*0/5|dense.*(hemip|weakness|paresis)', text)),
            'unable_to_walk': bool(re.search(r'unable to (walk|ambulate)', text)),
            'bedridden': bool(re.search(r'bed(ridden|bound)', text)),
            'incontinent': bool(re.search(r'incontinent', text)),
            'swallow_impairment': bool(re.search(r'swallow.*(fail|not pass|screen.*positive|impairment)|not passed.*swallow|npo.*swallow|swallow.*npo', text)),
            'severe_motor': bool(re.search(r'(0|1)/5|dense.*(weakness|hemip|paresis)|severe (hemiparesis|weakness)', text)),
        }

        severe_count = sum(1 for v in severe_indicators.values() if v)
        matched_deficits = [k for k, v in severe_indicators.items() if v]

        # mRS 5: Very severe disability - bedridden/incontinent/constant care required
        # Only assign mRS 5 if explicitly bedridden or incontinent or constant care
        if severe_indicators.get('bedridden') and (severe_indicators.get('incontinent') or severe_indicators.get('unable_to_walk')):
            return {
                "mrs_score": 5,
                "mrs_category": mrs_categories[5],
                "matched_pattern": "multi_deficit_severe:bedridden_with_incontinence_or_unable_to_walk",
                "confidence": "moderate",
                "deficits_matched": matched_deficits
            }

        # mRS 4: Moderately severe disability - unable to walk & attend to bodily needs
        # Dense hemiparesis + aphasia + additional deficits = unable to function independently
        if severe_count >= 3 and severe_indicators.get('aphasia') and severe_indicators.get('hemiplegia'):
            return {
                "mrs_score": 4,
                "mrs_category": mrs_categories[4],
                "matched_pattern": f"multi_deficit_moderately_severe:3+deficits_with_aphasia_and_hemiplegia",
                "confidence": "moderate",
                "deficits_matched": matched_deficits
            }
        if severe_count >= 3 and (severe_indicators.get('severe_motor') or severe_indicators.get('hemiplegia')) and severe_indicators.get('aphasia'):
            return {
                "mrs_score": 4,
                "mrs_category": mrs_categories[4],
                "matched_pattern": f"multi_deficit_moderately_severe:motor_and_language_deficits",
                "confidence": "moderate",
                "deficits_matched": matched_deficits
            }
        if severe_indicators.get('unable_to_walk') and (severe_indicators.get('aphasia') or severe_indicators.get('swallow_impairment')):
            return {
                "mrs_score": 4,
                "mrs_category": mrs_categories[4],
                "matched_pattern": "unable_to_walk_with_aphasia_or_swallow_impairment",
                "confidence": "moderate",
                "deficits_matched": matched_deficits
            }

        # Then try individual deficit patterns
        for score, patterns in deficit_patterns:
            for pattern in patterns:
                if re.search(pattern, text):
                    return {
                        "mrs_score": score,
                        "mrs_category": mrs_categories[score],
                        "matched_pattern": f"deficit_pattern:{pattern}",
                        "confidence": "moderate"
                    }

    # Broader assessment fallback
    general_independent = [r'independent', r'self.care', r'ambulatory',
                           r'living at home', r'lives at home', r'lives alone']
    general_dependent = [r'(?<!in)dependent', r'assisted', r'help with',
                         r'nursing (home|facility)', r'caregiver',
                         r'requires assistance', r'requires help',
                         r'needs help', r'supervision']

    ind_count = sum(1 for p in general_independent if re.search(p, text))
    dep_count = sum(1 for p in general_dependent if re.search(p, text))

    if ind_count > dep_count and ind_count > 0:
        return {"mrs_score": 0, "mrs_category": mrs_categories[0],
                "matched_pattern": "general_independence", "confidence": "low"}
    elif dep_count > 0:
        return {"mrs_score": 3, "mrs_category": mrs_categories[3],
                "matched_pattern": "general_dependence", "confidence": "low"}
    else:
        return {"mrs_score": None, "mrs_category": "Unable to determine from available documentation",
                "matched_pattern": None, "confidence": "insufficient_data"}


def extract_baseline_text(clinical_text: str) -> str:
    """
    Extract text related to pre-stroke baseline functional status.
    Identifies sentences that describe baseline/pre-morbid function,
    including 'Baseline function:' clauses.
    """
    # Split into sentences on period+space boundaries
    sentences = re.split(r'(?<=[.!?])\s+', clinical_text)

    baseline_keywords = [
        r'baseline', r'pre.?morbid', r'pre.?stroke',
        r'prior to (stroke|event|presentation|admission)',
        r'before (the |this )?(stroke|event|presentation|onset)',
        r'previously (independent|ambulatory|living)',
        r'before onset',
    ]

    # Post-stroke keywords to EXCLUDE from baseline
    post_stroke_exclusion = [
        r'(?<!moderately )moderate disability', r'(?<!moderately )severe disability',
        r'early after (treatment|stroke|event)', r'after treatment',
        r'unable to (walk|move|ambulate)', r'bedbound', r'bedridden',
        r'npo', r'swallow.*fail', r'slp consult',
    ]

    baseline_sentences = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        sentence_lower = sentence.lower()

        # Skip sentences that describe post-stroke state (but allow 'moderately severe disability')
        is_post_stroke = False
        for exc_kw in post_stroke_exclusion:
            if re.search(exc_kw, sentence_lower):
                is_post_stroke = True
                break
        if is_post_stroke:
            continue

        for kw in baseline_keywords:
            if re.search(kw, sentence_lower):
                baseline_sentences.append(sentence)
                break

    return ' '.join(baseline_sentences) if baseline_sentences else ''


def extract_current_text(clinical_text: str) -> str:
    """
    Extract text related to current/post-stroke functional status.
    Removes only explicit baseline/pre-morbid sentences, keeping all
    acute exam findings and assessment text for mRS scoring.
    """
    # Split into sentences on period+space boundaries
    sentences = re.split(r'(?<=[.!?])\s+', clinical_text)

    # Only exclude sentences that are explicitly about baseline function
    baseline_only_keywords = [
        r'^baseline (function|functional status|independent)',
        r'^pre.?morbid (function|status)',
        r'^pre.?stroke (function|status|baseline)',
    ]

    result_sentences = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        sentence_lower = sentence.lower()
        # Only exclude sentences that are purely about baseline
        is_baseline_only = False
        for kw in baseline_only_keywords:
            if re.search(kw, sentence_lower):
                is_baseline_only = True
                break
        if not is_baseline_only:
            result_sentences.append(sentence)

    return ' '.join(result_sentences) if result_sentences else clinical_text


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Modified Rankin Scale score from EHR data"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID for whom to calculate the mRS score"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    raw_result = await get_patient_data(patient_id)

    # Parse admission records
    admission_data = raw_result.get("admission", raw_result) if isinstance(raw_result, dict) else raw_result
    rows = parse_mcp_result(admission_data)

    # Parse exam reports
    exam_data = raw_result.get("exams", []) if isinstance(raw_result, dict) else []
    exam_rows = parse_mcp_result(exam_data)

    past_medical_history_text = ""
    personal_history_text = ""
    full_text = ""
    exam_text = ""

    for row in rows:
        if isinstance(row, dict):
            if row.get("past_medical_history"):
                past_medical_history_text += " " + str(row["past_medical_history"])
            if row.get("personal_history"):
                personal_history_text += " " + str(row["personal_history"])
            for field in ["present_illness", "document_content", "chief_complaints"]:
                if row.get(field):
                    full_text += " " + str(row[field])

    for row in exam_rows:
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report", "summary_note", "radiology_note"]:
                if row.get(field):
                    exam_text += " " + str(row[field])

    past_medical_history_text = past_medical_history_text.strip()
    personal_history_text = personal_history_text.strip()
    full_text = full_text.strip()
    exam_text = exam_text.strip()
    combined_text = (full_text + " " + exam_text).strip()

    if not combined_text and not past_medical_history_text:
        print(json.dumps({
            "patient_id": patient_id,
            "pre_stroke_mrs": {"mrs_score": None,
                "mrs_category": "Unable to determine - no clinical documentation found",
                "confidence": "insufficient_data", "evidence": []},
            "current_mrs": {"mrs_score": None,
                "mrs_category": "Unable to determine - no clinical documentation found",
                "confidence": "insufficient_data", "evidence": []}
        }, indent=2))
        return

    # Pre-stroke baseline mRS:
    # Use past_medical_history as primary source (it describes pre-stroke state)
    # Also extract baseline-specific sentences from full text
    baseline_input = past_medical_history_text
    if personal_history_text:
        baseline_input += " " + personal_history_text
    extracted_baseline = extract_baseline_text(full_text)
    if extracted_baseline:
        baseline_input += " " + extracted_baseline
    baseline_input = baseline_input.strip()

    if not baseline_input:
        baseline_input = full_text  # fallback

    pre_stroke_result = determine_mrs_score(baseline_input, use_deficit_patterns=False)

    # Inference: if only negative PMH found and patient received acute stroke
    # interventions (thrombolysis/thrombectomy), infer pre-stroke mRS = 0
    # since these interventions typically require pre-stroke mRS <= 1
    if pre_stroke_result["mrs_score"] is None or pre_stroke_result["confidence"] == "insufficient_data":
        full_text_lower = full_text.lower()
        negative_pmh_only = bool(re.search(r'no history of|no recent|no known', past_medical_history_text.lower()))
        has_positive_disability = bool(re.search(r'dependent|disability|assistance|wheelchair|bedridden|nursing home|caregiver', past_medical_history_text.lower()))
        received_acute_intervention = bool(re.search(r' alteplase|thrombectomy|thrombolysis|endovascular|reperfusion', full_text_lower))
        if negative_pmh_only and not has_positive_disability and received_acute_intervention:
            pre_stroke_result = {
                "mrs_score": 0,
                "mrs_category": get_mrs_categories()[0],
                "matched_pattern": "inferred_from_negative_pmh_and_acute_intervention",
                "confidence": "moderate"
            }

    # Current/post-stroke mRS:
    # Remove only the baseline sentence, keep all exam findings
    # Include both admission text and exam report text
    current_input = extract_current_text(full_text)
    if exam_text:
        current_input = (current_input + " " + exam_text).strip()
    if not current_input:
        current_input = combined_text  # fallback
    current_result = determine_mrs_score(current_input, use_deficit_patterns=True)

    # Extract evidence phrases
    evidence_baseline = []
    evidence_current = []
    all_text = (past_medical_history_text + " " + full_text + " " + exam_text).lower()

    baseline_phrases = ["baseline independent", "independent in activities of daily living",
                       "lives independently", "fully independent", "no history of",
                       "no anticoagulant", "no prior",
                       "moderately severe disability", "requires assistance with ambulation",
                       "requires assistance with bodily needs"]
    current_phrases = ["moderate disability", "requires some help", "severe disability",
                      "requires assistance", "needs help", "bedbound", "bedridden",
                      "wheelchair", "nursing home", "aphasia",
                      "moderately severe disability", "requires assistance with ambulation",
                      "right arm 0/5", "hemiplegia", "hemiparesis",
                      "homonymous hemianopia", "gaze preference", "facial weakness",
                      "facial droop", "sensory loss"]

    for phrase in baseline_phrases:
        if phrase in all_text:
            evidence_baseline.append(phrase)
    for phrase in current_phrases:
        if phrase in all_text:
            evidence_current.append(phrase)

    output = {
        "patient_id": patient_id,
        "pre_stroke_mrs": {
            "mrs_score": pre_stroke_result["mrs_score"],
            "mrs_category": pre_stroke_result["mrs_category"],
            "confidence": pre_stroke_result["confidence"],
            "matched_pattern": pre_stroke_result["matched_pattern"],
            "evidence": evidence_baseline if evidence_baseline else ["Based on baseline clinical documentation"]
        },
        "current_mrs": {
            "mrs_score": current_result["mrs_score"],
            "mrs_category": current_result["mrs_category"],
            "confidence": current_result["confidence"],
            "matched_pattern": current_result["matched_pattern"],
            "evidence": evidence_current if evidence_current else ["Based on current clinical documentation"]
        }
    }

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
