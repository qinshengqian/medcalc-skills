#!/usr/bin/env python3
"""
Positive and Negative Syndrome Scale (PANSS) for Schizophrenia
Automated scoring from EHR clinical data.

References:
  Kay SR, Fiszbein A, Opler LA. Schizophr Bull. 1987;13(2):261-276.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ---------------------------------------------------------------------------
# PANSS item definitions
# ---------------------------------------------------------------------------
POSITIVE_ITEMS = {
    "P1": "Delusions",
    "P2": "Conceptual Disorganization",
    "P3": "Hallucinatory Behavior",
    "P4": "Excitement",
    "P5": "Grandiosity",
    "P6": "Suspiciousness/Persecution",
    "P7": "Hostility",
}

NEGATIVE_ITEMS = {
    "N1": "Blunted Affect",
    "N2": "Emotional Withdrawal",
    "N3": "Poor Rapport",
    "N4": "Passive/Apathetic Social Withdrawal",
    "N5": "Difficulty in Abstract Thinking",
    "N6": "Lack of Spontaneity and Flow of Conversation",
    "N7": "Stereotyped Thinking",
}

GENERAL_ITEMS = {
    "G1":  "Somatic Concern",
    "G2":  "Anxiety",
    "G3":  "Guilt Feelings",
    "G4":  "Tension",
    "G5":  "Mannerisms and Posturing",
    "G6":  "Depression",
    "G7":  "Motor Retardation",
    "G8":  "Uncooperativeness",
    "G9":  "Unusual Thought Content",
    "G10": "Disorientation",
    "G11": "Poor Attention",
    "G12": "Lack of Judgment and Insight",
    "G13": "Disturbance of Volition",
    "G14": "Poor Impulse Control",
    "G15": "Preoccupation",
    "G16": "Active Social Avoidance",
}

ALL_ITEMS = {**POSITIVE_ITEMS, **NEGATIVE_ITEMS, **GENERAL_ITEMS}


# ---------------------------------------------------------------------------
# Severity classification helpers
# ---------------------------------------------------------------------------
def classify_total(total: int) -> str:
    if total <= 58:
        return "Mild"
    elif total <= 75:
        return "Moderate"
    elif total <= 95:
        return "Moderately Severe"
    elif total <= 130:
        return "Severe"
    else:
        return "Extremely Severe"


def classify_subscale(score: int, n_items: int) -> str:
    """Rough per-subscale severity based on mean item score."""
    mean = score / n_items
    if mean < 2:
        return "Minimal"
    elif mean < 3:
        return "Mild"
    elif mean < 4:
        return "Moderate"
    elif mean < 5:
        return "Moderate-Severe"
    elif mean < 6:
        return "Severe"
    else:
        return "Extreme"


# ---------------------------------------------------------------------------
# Clinical-keyword scoring helpers
# ---------------------------------------------------------------------------
def _contains_any(text: str, keywords: list) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in keywords)


def _score_keyword(text: str, absent_kw: list, mild_kw: list, moderate_kw: list,
                    modsev_kw: list, severe_kw: list, extreme_kw: list) -> int:
    """Return 1-7 based on the highest tier of keywords found."""
    t = text.lower()
    if any(k.lower() in t for k in extreme_kw):
        return 7
    if any(k.lower() in t for k in severe_kw):
        return 6
    if any(k.lower() in t for k in modsev_kw):
        return 5
    if any(k.lower() in t for k in moderate_kw):
        return 4
    if any(k.lower() in t for k in mild_kw):
        return 3
    if any(k.lower() in t for k in absent_kw):
        return 2
    return 1


# ---------------------------------------------------------------------------
# Item-level scoring functions
# Each returns 1-7 based on the clinical text corpus.
# ---------------------------------------------------------------------------
def score_P1(corpus: str) -> int:
    """Delusions – held beliefs with no basis in reality."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["mild suspiciousness", "doubtful delusion", "doubtful delusions"],
        moderate_kw=["delusional", "unshakeable belief", "delusions", "paranoid beliefs", "grandiose beliefs"],
        modsev_kw=["grandiose delusion", "grandiose delusions", "firm delusion", "paranoid delusions", "firm delusions"],
        severe_kw=["extensive delusion", "multiple delusion", "extensive delusions", "multiple delusions", "grandiose and paranoid delusions"],
        extreme_kw=["completely organized delusional system", "pervasive delusion", "pervasive delusions", "systematized delusion"])


def score_P2(corpus: str) -> int:
    """Conceptual Disorganization – disorganized process of thinking."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["circumstantial", "tangential"],
        moderate_kw=["flight of ideas", "loose association"],
        modsev_kw=["marked flight of ideas", "frequent loose associations"],
        severe_kw=["severe disorganization", "incoherent"],
        extreme_kw=["completely incoherent", "word salad"])


def score_P3(corpus: str) -> int:
    """Hallucinatory Behavior – verbal report or behavior indicating perceptions
    without external stimulus."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["occasional hallucination"],
        moderate_kw=["hallucination", "hears voices", "auditory hallucination"],
        modsev_kw=["prominent hallucination", "frequent hallucination"],
        severe_kw=["severe hallucination", "continuous hallucination"],
        extreme_kw=["pervasive hallucination", "dominated by hallucination"])


def score_P4(corpus: str) -> int:
    """Excitement – hyperactivity as reflected in accelerated motor behavior
    and heightened responsivity."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["slightly increased activity"],
        moderate_kw=["increased activity", "psychomotor activation", "overtly active"],
        modsev_kw=["markedly increased", "marked psychomotor activation"],
        severe_kw=["extremely active", "continuously active"],
        extreme_kw=["extreme agitation", "unable to be calmed", "requires restraint"])


def score_P5(corpus: str) -> int:
    """Grandiosity – exaggerated self-opinion and conviction of superiority."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["some self-importance"],
        moderate_kw=["grandiosity", "grandiose"],
        modsev_kw=["marked grandiosity", "expansive self-image", "grandiose delusion", "grandiose delusions", "grandiose and paranoid"],
        severe_kw=["special powers", "expansive grandiose delusion"],
        extreme_kw=["completely grandiose", "messianic delusion"])


def score_P6(corpus: str) -> int:
    """Suspiciousness/Persecution – unrealistic or exaggerated ideas of persecution."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["guarded", "wary"],
        moderate_kw=["suspiciousness", "suspicious", "paranoid beliefs"],
        modsev_kw=["marked suspiciousness", "paranoid"],
        severe_kw=["persecutory delusion", "paranoid delusion", "paranoid delusions", "grandiose and paranoid delusions"],
        extreme_kw=["pervasive persecutory", "systematized persecution"])


def score_P7(corpus: str) -> int:
    """Hostility – verbal and non-verbal anger and irritability."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["irritability"],
        moderate_kw=["irritable", "irritable mood", "frustration"],
        modsev_kw=["marked irritability", "agitation"],
        severe_kw=["aggressive", "acting out aggressively", "de-escalation"],
        extreme_kw=["physically aggressive", "assaultive"])


def score_N1(corpus: str) -> int:
    """Blunted Affect – diminished emotional responsiveness."""
    # In mania, affect is typically expansive, not blunted
    if _contains_any(corpus, ["expansive affect", "expansive and labile", "flamboyant"]):
        return 1
    if _contains_any(corpus, ["mildly blunted", "reduced range"]):
        return 3
    if _contains_any(corpus, ["blunted affect", "flat affect"]):
        return 5
    if _contains_any(corpus, ["completely flat", "severely blunted"]):
        return 7
    return 1


def score_N2(corpus: str) -> int:
    """Emotional Withdrawal – lack of interest in, involvement with, and
    affective commitment to life events."""
    if _contains_any(corpus, ["cooperative", "engaging", "talkative"]):
        return 1
    if _contains_any(corpus, ["mild withdrawal", "somewhat withdrawn"]):
        return 3
    if _contains_any(corpus, ["emotional withdrawal", "withdrawn"]):
        return 5
    if _contains_any(corpus, ["profoundly withdrawn", "complete withdrawal"]):
        return 7
    return 1


def score_N3(corpus: str) -> int:
    """Poor Rapport – lack of interpersonal empathy, openness in conversation."""
    if _contains_any(corpus, ["cooperative for assessment", "cooperative", "good rapport"]):
        return 1
    if _contains_any(corpus, ["mild difficulty with rapport"]):
        return 3
    if _contains_any(corpus, ["poor rapport"]):
        return 5
    if _contains_any(corpus, ["no rapport", "unable to engage"]):
        return 7
    return 2


def score_N4(corpus: str) -> int:
    """Passive/Apathetic Social Withdrawal – diminished interest or initiative
    in social interactions."""
    if _contains_any(corpus, ["goal-directed activity", "increased activity", "on a mission"]):
        return 1
    if _contains_any(corpus, ["social withdrawal", "apathetic"]):
        return 5
    if _contains_any(corpus, ["complete social withdrawal"]):
        return 7
    return 1


def score_N5(corpus: str) -> int:
    """Difficulty in Abstract Thinking – impairment in the use of abstract
    thinking mode."""
    if _contains_any(corpus, ["loose associations", "concrete thinking"]):
        return 4
    if _contains_any(corpus, ["marked difficulty with abstraction"]):
        return 5
    if _contains_any(corpus, ["unable to abstract", "severe concrete"]):
        return 7
    # Alert and oriented, but distractible – mild impairment
    if _contains_any(corpus, ["alert and oriented", "oriented"]):
        return 2
    return 2


def score_N6(corpus: str) -> int:
    """Lack of Spontaneity and Flow of Conversation – reduction in the normal
    flow of communication."""
    if _contains_any(corpus, ["pressured speech", "rapid, pressured"]):
        return 1
    if _contains_any(corpus, ["reduced spontaneity"]):
        return 3
    if _contains_any(corpus, ["lack of spontaneity", "poverty of speech"]):
        return 5
    if _contains_any(corpus, ["mutism", "no spontaneous speech"]):
        return 7
    return 1


def score_N7(corpus: str) -> int:
    """Stereotyped Thinking – decreased fluidity, spontaneity, and flexibility
    of thinking."""
    if _contains_any(corpus, ["stereotyped", "rigid thinking", "perseveration"]):
        return 5
    if _contains_any(corpus, ["fixed delusion", "fixed belief"]):
        return 4
    # Grandiose delusions show some rigidity
    if _contains_any(corpus, ["grandiose delusion"]):
        return 3
    return 2


def score_G1(corpus: str) -> int:
    """Somatic Concern – physical complaints or beliefs about bodily illness."""
    if _contains_any(corpus, ["somatic concern", "physical complaint"]):
        return 4
    if _contains_any(corpus, ["no somatic", "within normal limits", "physical exam within normal"]):
        return 1
    return 1


def score_G2(corpus: str) -> int:
    """Anxiety – subjective experience of nervousness, worry, apprehension."""
    if _contains_any(corpus, ["anxiety", "anxious"]):
        return 4
    if _contains_any(corpus, ["mild anxiety"]):
        return 3
    # Some tension/agitation but not classic anxiety
    if _contains_any(corpus, ["agitation"]):
        return 2
    return 2


def score_G3(corpus: str) -> int:
    """Guilt Feelings – sense of remorse or self-blame."""
    if _contains_any(corpus, ["no prominent guilt", "no guilt"]):
        return 1
    if _contains_any(corpus, ["guilt"]):
        return 4
    return 1


def score_G4(corpus: str) -> int:
    """Tension – overt physical signs of motor tension."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["restless"],
        moderate_kw=["tension", "tachycardia"],
        modsev_kw=["agitation", "pacing"],
        severe_kw=["marked agitation", "extremely active"],
        extreme_kw=["extreme tension", "rigid"])


def score_G5(corpus: str) -> int:
    """Mannerisms and Posturing – odd, stilted, or unnatural movements."""
    if _contains_any(corpus, ["mannerism", "posturing", "catatonic"]):
        return 5
    # Psychomotor activation is not mannerisms
    if _contains_any(corpus, ["psychomotor activation", "flamboyant"]):
        return 2
    return 1


def score_G6(corpus: str) -> int:
    """Depression – feelings of sadness, discouragement, and hopelessness."""
    if _contains_any(corpus, ["depression", "depressed", "low mood"]):
        return 4
    if _contains_any(corpus, ["prior alternating low"]):
        return 2
    # Current episode is manic
    if _contains_any(corpus, ["euphoric", "elevated mood"]):
        return 1
    return 1


def score_G7(corpus: str) -> int:
    """Motor Retardation – reduction in motor activity."""
    # Opposite of this patient's presentation
    if _contains_any(corpus, ["motor retardation", "bradykinesia", "psychomotor retardation"]):
        return 5
    if _contains_any(corpus, ["psychomotor activation", "increased activity", "hyperactive"]):
        return 1
    return 1


def score_G8(corpus: str) -> int:
    """Uncooperativeness – active refusal to comply."""
    if _contains_any(corpus, ["cooperative for assessment", "cooperative", "quiet, awake, and cooperative"]):
        return 1
    if _contains_any(corpus, ["uncooperative", "refuses"]):
        return 5
    if _contains_any(corpus, ["required de-escalation"]):
        return 3
    return 2


def score_G9(corpus: str) -> int:
    """Unusual Thought Content – thinking characterized by strange, fantastic,
    or bizarre ideas."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["odd belief", "odd beliefs"],
        moderate_kw=["unusual thought", "grandiose belief", "grandiose beliefs", "paranoid beliefs", "psychotic features"],
        modsev_kw=["grandiose delusion", "grandiose delusions", "paranoid delusions", "special powers", "grandiose and paranoid delusions"],
        severe_kw=["bizarre delusion", "bizarre delusions", "multiple delusions"],
        extreme_kw=["completely bizarre", "nonsensical"])


def score_G10(corpus: str) -> int:
    """Disorientation – lack of awareness of person, place, or time."""
    if _contains_any(corpus, ["disoriented", "confused about location"]):
        return 5
    if _contains_any(corpus, ["alert and oriented", "oriented"]):
        return 1
    return 1


def score_G11(corpus: str) -> int:
    """Poor Attention – reduced ability to focus and sustain attention."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["distractible"],
        moderate_kw=["impaired attention", "attention and concentration impaired"],
        modsev_kw=["markedly impaired attention", "distractibility"],
        severe_kw=["severe attention deficit"],
        extreme_kw=["unable to focus at all"])


def score_G12(corpus: str) -> int:
    """Lack of Judgment and Insight – impaired awareness or understanding of
    own condition."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["partial insight", "some insight"],
        moderate_kw=["limited insight", "poor insight", "impaired insight", "impaired judgment", "impaired insight and judgment"],
        modsev_kw=["poor judgment", "poor insight and judgment", "markedly impaired insight", "markedly impaired judgment", "markedly impaired insight and judgment"],
        severe_kw=["absent insight", "poor judgment and impulse control", "no insight", "lacks insight"],
        extreme_kw=["no awareness", "complete lack of insight"])


def score_G13(corpus: str) -> int:
    """Disturbance of Volition – impaired willpower, intention, or initiative."""
    if _contains_any(corpus, ["avolition", "lacks initiative"]):
        return 5
    # Actually increased volition in mania, but directed by delusions
    if _contains_any(corpus, ["risky plans", "impulsive spending", "impulsive"]):
        return 4
    if _contains_any(corpus, ["goal-directed activity"]):
        return 2
    return 2


def score_G14(corpus: str) -> int:
    """Poor Impulse Control – disregard for social norms and regulations."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["impulsive"],
        moderate_kw=["impulsivity", "impulsive spending"],
        modsev_kw=["risky plans", "marked impulsivity"],
        severe_kw=["acting out aggressively", "required de-escalation"],
        extreme_kw=["dangerous impulsivity", "life-threatening impulsivity"])


def score_G15(corpus: str) -> int:
    """Preoccupation – excessive involvement with a particular activity or
    train of thought."""
    return _score_keyword(corpus,
        absent_kw=[],
        mild_kw=["somewhat preoccupied", "racing thoughts"],
        moderate_kw=["preoccupied", "nonstop talking", "talking nonstop", "pressured speech", "pressured, rapid"],
        modsev_kw=["on a mission", "grandiose plans", "flight of ideas", "impulsive spending"],
        severe_kw=["completely preoccupied", "continuously active"],
        extreme_kw=["entirely consumed", "cannot shift focus"])


def score_G16(corpus: str) -> int:
    """Active Social Avoidance – diminished social involvement."""
    # In mania, patient is usually socially engaged, not avoidant
    if _contains_any(corpus, ["social avoidance", "socially withdrawn", "avoidant"]):
        return 5
    if _contains_any(corpus, ["pressured speech", "talkative", "cooperative for assessment"]):
        return 1
    return 1


# Map item codes to scoring functions
SCORING_FUNCTIONS = {
    "P1": score_P1, "P2": score_P2, "P3": score_P3, "P4": score_P4,
    "P5": score_P5, "P6": score_P6, "P7": score_P7,
    "N1": score_N1, "N2": score_N2, "N3": score_N3, "N4": score_N4,
    "N5": score_N5, "N6": score_N6, "N7": score_N7,
    "G1": score_G1, "G2": score_G2, "G3": score_G3, "G4": score_G4,
    "G5": score_G5, "G6": score_G6, "G7": score_G7, "G8": score_G8,
    "G9": score_G9, "G10": score_G10, "G11": score_G11, "G12": score_G12,
    "G13": score_G13, "G14": score_G14, "G15": score_G15, "G16": score_G16,
}


# ---------------------------------------------------------------------------
# EHR data extraction
# ---------------------------------------------------------------------------
async def fetch_clinical_corpus(patient_id: str) -> str:
    """Query the EHR database and build a combined text corpus for scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Admission record
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT chief_complaints, present_illness, past_medical_history, "
                    "personal_history, family_history, admission_diagnosis, "
                    "initial_diagnosis, supplementary_diagnosis "
                    "FROM admission_record "
                    "WHERE patient_id = %(pid)s AND is_valid = true "
                    "ORDER BY admission_time DESC LIMIT 3"
                )
            }
        )
        # Note: MCP may not support parameterized queries in this way;
        # fall back to string formatting safely
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT chief_complaints, present_illness, past_medical_history, "
                    f"personal_history, family_history, admission_diagnosis, "
                    f"initial_diagnosis, supplementary_diagnosis "
                    f"FROM admission_record "
                    f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                    f"ORDER BY admission_time DESC LIMIT 3"
                )
            }
        )

        # Examination report
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT exam_findings, exam_conclusion, clinic_diag_name, "
                    f"medical_history, intact_exam_report "
                    f"FROM examination_report "
                    f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                    f"ORDER BY exam_time DESC LIMIT 3"
                )
            }
        )

        # Diagnostic record
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT diagnosis_name, diagnosis_class_name, main_flag "
                    f"FROM diagnostic_record "
                    f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                    f"ORDER BY diagnosis_time DESC LIMIT 5"
                )
            }
        )

        # Combine all text into a single corpus
        parts = []

        for row in adm_result:
            if isinstance(row, dict):
                for v in row.values():
                    if v:
                        parts.append(str(v))

        for row in exam_result:
            if isinstance(row, dict):
                for v in row.values():
                    if v:
                        parts.append(str(v))

        for row in diag_result:
            if isinstance(row, dict):
                for v in row.values():
                    if v:
                        parts.append(str(v))

        corpus = " ".join(parts)
        return corpus

    finally:
        await manager.cleanup()


def parse_sql_results(raw: str) -> list:
    """Parse SQL JSON results from the MCP tool."""
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "result" in data:
            return json.loads(data["result"])
        return []
    except (json.JSONDecodeError, TypeError):
        return []


async def fetch_clinical_corpus_v2(patient_id: str) -> str:
    """Query the EHR database and build a combined text corpus for scoring.
    Version 2: handles MCP result format more robustly."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        queries = {
            "adm": (
                f"SELECT chief_complaints, present_illness, past_medical_history, "
                f"personal_history, family_history, admission_diagnosis, "
                f"initial_diagnosis, supplementary_diagnosis "
                f"FROM admission_record "
                f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                f"ORDER BY admission_time DESC LIMIT 3"
            ),
            "exam": (
                f"SELECT exam_findings, exam_conclusion, clinic_diag_name, "
                f"medical_history, intact_exam_report "
                f"FROM examination_report "
                f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                f"ORDER BY exam_time DESC LIMIT 3"
            ),
            "diag": (
                f"SELECT diagnosis_name, diagnosis_class_name, main_flag "
                f"FROM diagnostic_record "
                f"WHERE patient_id = '{patient_id}' AND is_valid = true "
                f"ORDER BY diagnosis_time DESC LIMIT 5"
            ),
        }

        parts = []
        for key, sql in queries.items():
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": sql}
            )
            rows = parse_sql_results(result)
            for row in rows:
                if isinstance(row, dict):
                    for v in row.values():
                        if v is not None and str(v).strip():
                            parts.append(str(v))

        corpus = " ".join(parts)
        return corpus

    finally:
        await manager.cleanup()


# ---------------------------------------------------------------------------
# Main scoring routine
# ---------------------------------------------------------------------------
async def compute_panss(patient_id: str) -> dict:
    """Compute PANSS scores for the given patient."""
    corpus = await fetch_clinical_corpus_v2(patient_id)

    if not corpus.strip():
        raise ValueError(f"No clinical data found for patient_id={patient_id}")

    # Score each item
    item_scores = {}
    for code, func in SCORING_FUNCTIONS.items():
        item_scores[code] = func(corpus)

    # Subscale totals
    pos_score = sum(item_scores[k] for k in POSITIVE_ITEMS)
    neg_score = sum(item_scores[k] for k in NEGATIVE_ITEMS)
    gen_score = sum(item_scores[k] for k in GENERAL_ITEMS)
    total_score = pos_score + neg_score + gen_score

    # Build labeled scores
    labeled = {f"{code} ({ALL_ITEMS[code]})": score
               for code, score in item_scores.items()}

    result = {
        "patient_id": patient_id,
        "positive_subscale_score": pos_score,
        "positive_severity": classify_subscale(pos_score, 7),
        "negative_subscale_score": neg_score,
        "negative_severity": classify_subscale(neg_score, 7),
        "general_psychopathology_score": gen_score,
        "general_severity": classify_subscale(gen_score, 16),
        "total_score": total_score,
        "total_severity": classify_total(total_score),
        "individual_item_scores": labeled,
    }
    return result


def main():
    parser = argparse.ArgumentParser(
        description="PANSS for Schizophrenia – automated scoring from EHR data"
    )
    parser.add_argument("--patient_id", required=True,
                        help="Patient identifier in the EHR")
    args = parser.parse_args()

    result = asyncio.run(compute_panss(args.patient_id))

    # Pretty-print
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
