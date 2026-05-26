#!/usr/bin/env python3
"""
Clinician-Rated Dimensions of Psychosis Symptom Severity (CRDPSS) Calculator

Calculates CRDPSS domain scores and total based on EHR clinical data.
Each domain is rated 0-4: 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme.

8 Domains:
1. Hallucinations
2. Delusions
3. Disorganized speech
4. Abnormal psychomotor behavior
5. Negative symptoms
6. Impaired cognition
7. Depression
8. Mania
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_psychiatric_text(clinical_text: str) -> str:
    """Extract the mental status and symptom portions from clinical text,
    avoiding contamination from past medical history."""
    # Try to isolate current psychiatric assessment sections
    # Look for mental status section or present illness
    sections = []

    # Extract "mental status" section if present
    ms_match = re.search(
        r'mental status[:\s]*(.*?)(?=\n(?:studies|assessment|plan|past|family|physical|history)|$)',
        clinical_text, re.IGNORECASE | re.DOTALL
    )
    if ms_match:
        sections.append(ms_match.group(1))

    # Extract present illness section if present
    pi_match = re.search(
        r'(?:history of present illness|present illness|hpi)[:\s]*(.*?)(?=\n(?:past|family|physical|mental status|studies|assessment|plan)|$)',
        clinical_text, re.IGNORECASE | re.DOTALL
    )
    if pi_match:
        sections.append(pi_match.group(1))

    # Extract exam findings from psychiatric assessment
    exam_match = re.search(
        r'exam_findings[:\s]*(.*?)(?=exam_conclusion|$)',
        clinical_text, re.IGNORECASE | re.DOTALL
    )
    if exam_match:
        sections.append(exam_match.group(1))

    # Extract chief complaints
    cc_match = re.search(
        r'chief complaint[:\s]*(.*?)(?=\n(?:history|past|family|physical|mental|studies|assessment|plan|hpi)|$)',
        clinical_text, re.IGNORECASE | re.DOTALL
    )
    if cc_match:
        sections.append(cc_match.group(1))

    # If no sections found, use full text but remove past medical/psychiatric history
    if not sections:
        text = clinical_text
        # Remove past medical/psychiatric history sections
        text = re.sub(
            r'past (?:medical|psychiatric) history[:\s].*?(?=\n(?:family|personal|social|substance|history of present|mental|physical|studies|assessment|plan)|$)',
            '', text, flags=re.IGNORECASE | re.DOTALL
        )
        return text

    return ' '.join(sections)


def has_negation(text: str, term: str, window: int = 80) -> bool:
    """Check if a term is negated in the surrounding text."""
    for match in re.finditer(re.escape(term), text, re.IGNORECASE):
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        context = text[start:end]
        negation_patterns = [
            r'no\s+' + re.escape(term),
            r'not\s+' + re.escape(term),
            r'denies\s+' + re.escape(term),
            r'without\s+' + re.escape(term),
            r'absent\s+' + re.escape(term),
            r'negative\s+for\s+' + re.escape(term),
            term + r'\s+not\s+prominent',
            term + r'\s+are\s+not',
            term + r'\s+is\s+not',
            term + r'\s+minimal',
            term + r'\s+absent',
            'not prominent',
            'not prominent negative',
        ]
        for neg_pattern in negation_patterns:
            if re.search(neg_pattern, context, re.IGNORECASE):
                return True
    return False


def is_past_history(text: str, term: str, window: int = 120) -> bool:
    """Check if a term refers to past history rather than current symptoms."""
    for match in re.finditer(re.escape(term), text, re.IGNORECASE):
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        context = text[start:end]
        past_patterns = [
            r'prior\s+',
            r'previous\s+',
            r'past\s+(?:medical|psychiatric|history)',
            r'history\s+of\s+',
            r'\d+\s+years?\s+ago',
            r'~?\d+\s+(?:months?|years?)\s+ago',
        ]
        for past_pattern in past_patterns:
            if re.search(past_pattern, context, re.IGNORECASE):
                return True
    return False


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch comprehensive clinical data from EHR for CRDPSS rating."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for psychiatric clinical narrative
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, document_content,
                   special_examination, admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query examination reports for psychiatric assessment details
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    await manager.cleanup()

    def parse_mcp_result(raw_result):
        """Parse MCP SQL query result into a list of row dicts."""
        if raw_result is None:
            return []
        if isinstance(raw_result, str):
            try:
                parsed = json.loads(raw_result)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = raw_result

        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return parsed

        if isinstance(parsed, dict) and "result" in parsed:
            return parsed["result"]

        return []

    admission_rows = parse_mcp_result(admission_result)
    exam_rows = parse_mcp_result(exam_result)
    diag_rows = parse_mcp_result(diag_result)

    # Extract text content for rating
    clinical_text = ""

    for row in admission_rows:
        if isinstance(row, dict):
            for key in ["chief_complaints", "present_illness", "document_content", "special_examination"]:
                if row.get(key):
                    clinical_text += " " + str(row[key])

    for row in exam_rows:
        if isinstance(row, dict):
            for key in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                if row.get(key):
                    clinical_text += " " + str(row[key])

    for row in diag_rows:
        if isinstance(row, dict):
            if row.get("diagnosis_name"):
                clinical_text += " " + str(row["diagnosis_name"])

    return clinical_text.lower()


def rate_hallucinations(text: str) -> int:
    """Rate hallucinations severity (0-4).
    Key: intermittent mood-congruent = mild; frequent = moderate;
    persistent/significant impact = severe; overwhelming/dangerous commanding = extreme.
    """
    # Extract hallucination-specific context with NARROW window
    hall_contexts = []
    for m in re.finditer(r'(?:auditory|visual|tactile|olfactory)?\s*hallucination|hearing voices|voices (?:tell|that|saying)', text, re.IGNORECASE):
        start = max(0, m.start() - 60)
        end = min(len(text), m.end() + 60)
        hall_contexts.append(text[start:end])

    if not hall_contexts:
        return 0

    # Check for negation - 'no' directly before hallucination
    for ctx in hall_contexts:
        if re.search(r'(?:no|denies|without)\s+(?:current|active|auditory|visual)?\s*hallucination', ctx, re.IGNORECASE):
            return 0

    # Check each context for severity modifiers directly tied to hallucinations
    has_intermittent = False
    has_mood_congruent = False
    has_persistent = False
    has_command_dangerous = False
    has_command_like = False

    for ctx in hall_contexts:
        # Intermittent/occasional hallucinations
        if re.search(r'(?:intermittent|occasional)\s+(?:mood-congruent\s+)?(?:auditory\s+)?hallucination', ctx, re.IGNORECASE):
            has_intermittent = True
        # Mood-congruent hallucinations
        if re.search(r'mood.congruent.*hallucination|hallucination.*mood.congruent', ctx, re.IGNORECASE):
            has_mood_congruent = True
        # Persistent/continuous/frequent hallucinations
        if re.search(r'(?:persistent|continuous|frequent)\s+(?:auditory\s+)?hallucination', ctx, re.IGNORECASE):
            has_persistent = True
        # Dangerous command hallucinations
        if re.search(r'dangerous\s+command.*hallucination|command.*hallucination.*dangerous', ctx, re.IGNORECASE):
            has_command_dangerous = True
        # Command-like hallucinations (non-dangerous, e.g., laudatory/instructive)
        if re.search(r'command.{0,5}like.*hallucination|hallucination.*command.{0,5}like|laudatory.*command|command.*laudatory', ctx, re.IGNORECASE):
            has_command_like = True

    # Rate based on findings
    if has_command_dangerous:
        return 4
    if has_persistent:
        return 3
    # Command-like (non-dangerous) hallucinations = moderate (2) even if intermittent
    if has_command_like:
        return 2
    if has_intermittent or has_mood_congruent:
        return 1

    # Default moderate if hallucinations present without clear qualifiers
    return 2


def rate_delusions(text: str) -> int:
    """Rate delusions severity (0-4).
    Key: grandiose mood-congruent = moderate; firmly held = severe;
    completely systematized = extreme.
    """
    # Extract delusion-specific context with NARROW window
    del_contexts = []
    for m in re.finditer(r'delusion|grandios|paranoid|persecutory|referential|thought insertion|thought withdrawal|special abilit|chosen for', text, re.IGNORECASE):
        start = max(0, m.start() - 60)
        end = min(len(text), m.end() + 60)
        del_contexts.append(text[start:end])

    if not del_contexts:
        return 0

    # Check for negation - 'no' directly before delusion
    for ctx in del_contexts:
        if re.search(r'(?:no|denies|without)\s+(?:current|active)?\s*delusion|delusion\s+absent', ctx, re.IGNORECASE):
            return 0

    # Check each context for severity modifiers directly tied to delusions
    has_grandiose = False
    has_mood_congruent = False
    has_firm_severe = False
    has_systematized = False

    for ctx in del_contexts:
        # Grandiose delusions
        if re.search(r'grandios.*delusion|delusion.*grandios|grandiose', ctx, re.IGNORECASE):
            has_grandiose = True
        # Mood-congruent delusions
        if re.search(r'mood.congruent.*delusion|delusion.*mood.congruent', ctx, re.IGNORECASE):
            has_mood_congruent = True
        # Firmly held/severe/pervasive delusions
        if re.search(r'(?:firmly|firm|pervasive|severe)\s+(?:held\s+)?delusion|delusion\s+(?:firmly|firm|pervasive|severe)', ctx, re.IGNORECASE):
            has_firm_severe = True
        # Systematized/fixed/bizarre delusions
        if re.search(r'(?:systematized|fixed|bizarre)\s+delusion|delusion\s+(?:systematized|fixed|bizarre)', ctx, re.IGNORECASE):
            has_systematized = True

    # Rate based on findings
    if has_systematized:
        return 4
    if has_firm_severe:
        return 3
    if has_grandiose or has_mood_congruent:
        return 2

    # Check for persecutory/paranoid
    for ctx in del_contexts:
        if re.search(r'paranoid|persecutory|referential', ctx, re.IGNORECASE):
            return 3

    # Mild/transient
    for ctx in del_contexts:
        if re.search(r'mild|transient|overvalued', ctx, re.IGNORECASE):
            return 1

    # Default moderate if delusions present without clear qualifiers
    return 2


def rate_disorganized_speech(text: str) -> int:
    """Rate disorganized speech severity (0-4).
    Key: flight of ideas/tangentiality without frank disorganization = mild;
    moderate derailment = moderate; severely disorganized = severe;
    incoherent = extreme.
    """
    if re.search(r'incoherent|word salad', text):
        return 4
    if re.search(r'severely disorganized|severe derailment|markedly disorganized', text):
        return 3
    if re.search(r'moderate derailment|disorganized speech|moderately disorganized', text) and \
       not re.search(r'not frankly disorganized|not disorganized', text):
        return 2
    # Flight of ideas / tangentiality / pressured speech = mild disorganization
    if re.search(r'flight of ideas|tangential|pressured speech|difficult to interrupt|racing thought', text):
        if re.search(r'not frankly disorganized|not disorganized', text):
            return 1
        return 1
    return 0


def rate_psychomotor_behavior(text: str) -> int:
    """Rate abnormal psychomotor behavior severity (0-4).
    Key: catatonic features = extreme; markedly increased activity = severe;
    moderate hyperactivity = moderate; mild restlessness = mild.
    """
    if re.search(r'catatonic|stupor|waxy flexibility|mutism|posturing', text):
        return 4

    # Markedly increased activity, pacing, redirectable = severe (3)
    if re.search(r'markedly increased psychomotor|extremely.*active|marked.*psychomotor|pacing.*intrusive|hyperactive|marked.*activity', text):
        return 3

    if re.search(r'moderate.*activity|increased.*psychomotor|moderate.*agitat', text):
        return 2

    if re.search(r'mild.*activity|mild.*agitat|slightly increased|restless', text):
        return 1

    return 0


def rate_negative_symptoms(text: str) -> int:
    """Rate negative symptoms severity (0-4).
    Key: explicitly not prominent = absent; mild flattening = 1;
    moderate = 2; severe = 3.
    """
    # Explicitly negated or not prominent
    if re.search(r'negative symptom.*not prominent|not prominent.*negative|negative symptom.*minimal|minimal.*negative|negative symptom.*absent', text):
        return 0
    if has_negation(text, 'negative symptom'):
        return 0

    # Check for actual negative symptoms
    if re.search(r'flat affect|blunted affect|restricted.*emotional|avolition|alogia|anhedonia|asociality|emotional.*withdrawal', text):
        if re.search(r'severe|marked|profound', text):
            return 3
        if re.search(r'moderate', text):
            return 2
        return 1

    # If no mention of negative symptoms, assume absent
    return 0


def rate_impaired_cognition(text: str) -> int:
    """Rate impaired cognition severity (0-4).
    Key: distractibility with variable orientation = mild;
    moderate impairment = 2; severe = 3.
    """
    if re.search(r'severe.*cognitive|profoundly.*impair|disoriented.*all', text):
        return 3
    if re.search(r'moderate.*cognit|moderate.*impair.*cognit|moderate.*attention', text):
        return 2
    # Distractibility with variable orientation = mild
    if re.search(r'distractib|attention.*difficult|variably.*orient|variable orientation', text):
        return 1
    return 0


def rate_depression(text: str) -> int:
    """Rate depression severity (0-4).
    Key: Must be CURRENT depression, not past history.
    Irritable mood in context of mania does NOT count as depression.
    """
    # Extract depression-specific context
    dep_context = ""
    for m in re.finditer(r'depress|anhedonia|suicidal|hopeless|worthless|guilt|low mood|sad', text, re.IGNORECASE):
        start = max(0, m.start() - 150)
        end = min(len(text), m.end() + 150)
        dep_context += text[start:end] + " "

    if not dep_context:
        return 0

    # Check if ALL mentions of depression are in past history context
    dep_mentions = list(re.finditer(r'depress', dep_context, re.IGNORECASE))
    past_count = 0
    for dm in dep_mentions:
        s = max(0, dm.start() - 100)
        e = min(len(dep_context), dm.end() + 100)
        ctx = dep_context[s:e]
        if re.search(r'prior|previous|past|history of|~?\d+\s+(?:months?|years?)\s+ago|\d+\s+years?\s+ago', ctx, re.IGNORECASE):
            past_count += 1
        elif re.search(r'no.*depress|denies.*depress|without.*depress', ctx, re.IGNORECASE):
            past_count += 1

    # If all depression mentions are past history or negated, return 0
    if dep_mentions and past_count >= len(dep_mentions):
        return 0

    # Check for explicit current depression
    if re.search(r'current.*depress|depress.*current|now.*depress|depress.*now|currently.*depress', dep_context, re.IGNORECASE):
        if re.search(r'severe|suicidal|profound', dep_context, re.IGNORECASE):
            return 3
        if re.search(r'moderate', dep_context, re.IGNORECASE):
            return 2
        return 1

    # If there are non-past-history depression mentions
    if past_count < len(dep_mentions):
        if re.search(r'suicidal ideation|suicidality', dep_context, re.IGNORECASE):
            return 3
        if re.search(r'moderate.*depress', dep_context, re.IGNORECASE):
            return 2
        return 1

    return 0


def rate_mania(text: str) -> int:
    """Rate mania severity (0-4).
    Key: clear manic syndrome with multiple features = severe (3);
    extreme/life-threatening/delirious = extreme (4);
    hypomania = moderate (2); mild elevation = mild (1).
    """
    # Extract mania-specific context
    mania_context = ""
    for m in re.finditer(r'mania|manic|hypomania|elevated mood|euphori|expansive|pressured speech|decreased.*need.*sleep|reduced.*sleep|2.?3.?hours.*night', text, re.IGNORECASE):
        start = max(0, m.start() - 150)
        end = min(len(text), m.end() + 150)
        mania_context += text[start:end] + " "

    # Count manic features present in full text
    manic_features = 0
    if re.search(r'pressured speech|difficult to interrupt|loud.*speech', text):
        manic_features += 1
    if re.search(r'elevated mood|euphori|expansive|irritable mood', text):
        manic_features += 1
    if re.search(r'decreased.*need.*sleep|reduced.*sleep|less.*sleep|2.?3.?hours.*night|minimal sleep', text):
        manic_features += 1
    if re.search(r'flight of ideas|racing thought', text):
        manic_features += 1
    if re.search(r'increased.*energy|increased.*activity|hyperactive|pacing|goal.directed', text):
        manic_features += 1
    if re.search(r'grandios|special abilit|chosen', text):
        manic_features += 1
    if re.search(r'distractib', text):
        manic_features += 1
    if re.search(r'increased.*sociab|spending|risk.tak|risky', text):
        manic_features += 1

    if not mania_context and manic_features == 0:
        return 0

    # Check for extreme/delirious mania - must be specifically about mania being extreme
    if re.search(r'delirious.*mania|mania.*delirious|life.threatening.*mania|mania.*life.threatening|extreme.*mania|mania.*extreme', mania_context, re.IGNORECASE):
        return 4

    # Severe mania: multiple features with marked impairment OR explicitly severe
    if re.search(r'severe.*mania|severe.*manic|manic.*severe|mania.*severe|manic episode.*psychotic|mania.*psychotic|marked.*impair', mania_context, re.IGNORECASE) or \
       manic_features >= 5:
        return 3

    # Moderate mania / hypomania
    if re.search(r'hypomania|moderate.*mania|clear.*manic', mania_context, re.IGNORECASE) or manic_features >= 3:
        return 2

    # Mild
    if manic_features >= 1:
        return 1

    return 0


def calculate_crdpss(clinical_text: str) -> dict:
    """Calculate all CRDPSS domain scores based on clinical text."""
    scores = {
        "Hallucinations": rate_hallucinations(clinical_text),
        "Delusions": rate_delusions(clinical_text),
        "Disorganized_speech": rate_disorganized_speech(clinical_text),
        "Abnormal_psychomotor_behavior": rate_psychomotor_behavior(clinical_text),
        "Negative_symptoms": rate_negative_symptoms(clinical_text),
        "Impaired_cognition": rate_impaired_cognition(clinical_text),
        "Depression": rate_depression(clinical_text),
        "Mania": rate_mania(clinical_text),
    }
    scores["Total"] = sum(scores.values())
    return scores


def determine_dominant_syndrome(scores: dict, clinical_text: str = "") -> str:
    """Determine whether the presentation is mood-dominant or psychosis-dominant.
    
    Compare the core psychotic dimensions (hallucinations, delusions,
    disorganized speech) against mood dimensions (mania, depression).
    Psychomotor abnormalities and negative symptoms can be features of either
    syndrome and are not used to determine the dominant syndrome.
    
    If psychotic features are documented as mood-congruent and occurring
    exclusively during mood episodes, this strongly supports a mood-dominant
    presentation even if raw psychosis scores are numerically higher.
    """
    core_psychosis_score = (scores["Hallucinations"] + scores["Delusions"] +
                            scores["Disorganized_speech"])
    mood_score = scores["Mania"] + scores["Depression"]

    # Check for clinical indicators that psychotic features are secondary to mood
    mood_congruent_psychosis = False
    psychosis_only_during_mood = False
    
    if clinical_text:
        text = clinical_text.lower()
        # Explicit mood-congruent psychotic features
        if re.search(r'mood.congruent.*(psychotic|psychosis|hallucination|delusion)|(hallucination|delusion).*mood.congruent', text, re.IGNORECASE):
            mood_congruent_psychosis = True
        # Grandiose delusions in manic context are inherently mood-congruent
        if re.search(r'grandios', text, re.IGNORECASE) and scores["Mania"] >= 3:
            mood_congruent_psychosis = True
        # Clinical impression/diagnosis stating manic episode with psychotic features
        if re.search(r'manic episode with psychotic|bipolar.*psychotic feature|mania with psychotic', text, re.IGNORECASE):
            mood_congruent_psychosis = True
            psychosis_only_during_mood = True
        # Psychotic features occurring only/exclusively during mood episodes
        if re.search(r'(?:only|exclusively|solely)\s+(?:during|in|with)\s+(?:elevated|manic|mood|this)', text, re.IGNORECASE):
            psychosis_only_during_mood = True
        # Assessment indicating mood predominance
        if re.search(r'mania\s+predominat|manic\s+syndrome\s+predominat|mood.*predominat', text, re.IGNORECASE):
            psychosis_only_during_mood = True

    # If psychotic features are mood-congruent AND occur only during mood episodes,
    # this strongly suggests mood-dominant presentation
    if mood_congruent_psychosis and psychosis_only_during_mood:
        return "Mood-dominant (psychotic features are mood-congruent and secondary to the mood episode)"

    # If mood-congruent psychosis is detected with severe mania, classify as mood-dominant
    # since the psychosis is secondary to the mood disturbance
    if mood_congruent_psychosis and scores["Mania"] >= 3:
        return "Mood-dominant (psychotic features are mood-congruent and secondary to the mood episode)"
    
    if mood_score > core_psychosis_score:
        return "Mood-dominant (mood symptoms outweigh psychotic symptoms)"
    elif core_psychosis_score > mood_score:
        return "Psychosis-dominant (psychotic symptoms outweigh mood symptoms)"
    else:
        return "Mixed (mood and psychotic symptoms equally prominent)"


async def main_async(patient_id: str):
    """Main async function to compute CRDPSS."""
    clinical_text = await fetch_patient_data(patient_id)
    scores = calculate_crdpss(clinical_text)
    dominant = determine_dominant_syndrome(scores, clinical_text)

    print("=" * 60)
    print("Clinician-Rated Dimensions of Psychosis Symptom Severity")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print("-" * 60)
    print("Domain Scores (0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme):")
    print("-" * 60)
    for domain, score in scores.items():
        if domain != "Total":
            print(f"  {domain}: {score}")
    print("-" * 60)
    print(f"  TOTAL CRDPSS SCORE: {scores['Total']}")
    print("-" * 60)
    print(f"  Dominant Syndrome: {dominant}")
    print("=" * 60)

    return scores


def main():
    parser = argparse.ArgumentParser(
        description="Calculate CRDPSS for a patient based on EHR data"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate CRDPSS for"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()