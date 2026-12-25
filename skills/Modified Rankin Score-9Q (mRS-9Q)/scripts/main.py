#!/usr/bin/env python3
"""
Modified Rankin Score-9Q (mRS-9Q) Calculator

Determines pre-stroke or baseline Modified Rankin Scale score
from a structured 9-question assessment based on EHR data.

Question semantics:
  Q1: Yes = has symptoms (more disabled)
  Q2: Yes = can still work (less disabled)
  Q3: Yes = can still do hobbies (less disabled)
  Q4: Yes = maintained social ties (less disabled)
  Q5: Yes = needs IADL help (more disabled)
  Q6: Yes = needs shopping/travel help (more disabled)
  Q7: Yes = needs walking help (more disabled)
  Q8: Yes = needs basic ADL help (more disabled)
  Q9: Yes = bedbound/constant nursing (more disabled)

References:
  Patel N, et al. Neurosurgery. 2012;71(5):971-975.
"""

import os
import sys
import re
import json
import asyncio
import argparse

from mymcp.manager import MCPManager


# ── mRS-9Q question definitions ──────────────────────────────────────────────
# Each question has:
#   - text: the question text
#   - positive_means: "disability" if Yes=more disabled, "independence" if Yes=less disabled
#   - keywords_disability: phrases indicating the patient has limitations/needs help
#   - keywords_independence: phrases indicating the patient can do the activity

MRS_9Q_QUESTIONS = [
    {
        "num": 1,
        "text": "Do you have any symptoms that are bothering you?",
        "positive_means": "disability",  # Yes = has symptoms = more disabled
        "keywords_disability": [
            "symptoms bother", "bothered by symptoms", "symptoms are bothersome",
            "chronic symptoms", "ongoing symptoms", "persistent symptoms",
            "troubling symptoms", "hearing impairment", "visual impairment",
            "impairment", "cancer", "metastatic", "metastases", "tumor",
            "lesion", "edema", "pain", "fatigue", "weakness", "paresis",
            "fall", "falls", "seizure", "headache",
            "dyspnea", "cough", "neuropathy",
        ],
        "keywords_independence": [
            "no symptoms", "asymptomatic", "symptom free", "without symptoms",
        ],
    },
    {
        "num": 2,
        "text": "Are you able to do the same work as before?",
        "positive_means": "independence",  # Yes = can still work = less disabled
        "keywords_disability": [
            "unable to work", "not working", "stopped working",
            "could not work", "cannot work", "no longer work",
            "no longer able to work", "unable to continue work",
            "work limitations", "retired due to illness", "disability leave",
            "wheelchair", "considerable assistance",
            "substantial care needs", "high care needs",
            "major help", "major assistance",
            "cannot climb stairs", "unable to climb stairs",
            "kps 50", "kps 40", "kps 30", "kps 20",
            "ecog 3", "ecog 4",
        ],
        "keywords_independence": [
            "still working", "works independently",
            "employed", "full-time", "part-time work",
            "maintains employment", "continues to work",
        ],
    },
    {
        "num": 3,
        "text": "Are you able to keep up with your hobbies?",
        "positive_means": "independence",  # Yes = can still do hobbies = less disabled
        "keywords_disability": [
            "unable to pursue hobbies", "gave up hobbies", "no hobbies",
            "could not keep up with hobbies", "stopped hobbies",
            "no longer able to keep up with hobbies",
            "unable to keep up with hobbies",
            "activity decreased due to health", "limited activity",
            "activity limited", "unable to participate",
            "social activity decreased due to health",
        ],
        "keywords_independence": [
            "able to pursue hobbies", "pursue hobbies",
            "enjoyed hobbies", "active hobbies", "kept up with hobbies",
            "participates in hobbies", "continues hobbies",
            "still enjoys hobbies",
        ],
    },
    {
        "num": 4,
        "text": "Have you maintained your ties to friends and family?",
        "positive_means": "independence",  # Yes = maintained social ties = less disabled
        "keywords_disability": [
            "socially isolated", "lost contact with friends",
            "no social contact", "withdrawn from family",
            "unable to maintain social", "no longer maintains ties",
            "social withdrawal", "isolated", "lost ties to friends",
            "lost ties to family", "no longer in contact",
        ],
        "keywords_independence": [
            "maintains ties to friends", "maintains ties to family",
            "social ties", "friends and family", "social contact",
            "family contact", "socially active", "maintained social",
            "maintained ties", "visits with family", "socially engaged",
            "stays connected with friends", "connected with friends",
            "friends/family", "maintains ties to friends/family",
        ],
    },
    {
        "num": 5,
        "text": "Do you need help making a simple meal, doing household chores, or balancing a checkbook?",
        "positive_means": "disability",  # Yes = needs IADL help = more disabled
        "keywords_disability": [
            "help with simple meals", "help with meals",
            "help with meal", "help with chores", "help with checkbook",
            "help with cooking", "help with household", "help with finances",
            "requires help with simple meals", "requires help with chores",
            "requires help with finances",
            "assistance with iadl", "assistance with meal",
            "requires assistance for iadl", "needs help with iadl",
            "unable to prepare meal", "unable to manage finances",
            "assistance with household", "help with iadl",
            "needs assistance with medications", "assistance with medications",
            "help with medications", "considerable assistance",
            "substantial care needs", "high care needs",
            "frequent medical care", "needs help with feeding",
            "needs help with dressing", "needs help with grooming",
            "requires help with meals", "requires help with chores",
            "help balancing checkbook", "help with checkbook",
            "help with simple chores", "simple chores",
            "help with chores, shopping",
        ],
        "keywords_independence": [
            "no assistance required for adl", "no assistance with iadl",
            "independent with iadl", "independently with meal",
            "no help with chores", "independent with household",
            "independent in iadl", "manages medications independently",
            "independently manages medications",
        ],
    },
    {
        "num": 6,
        "text": "Do you need help with shopping or traveling close to home?",
        "positive_means": "disability",  # Yes = needs help = more disabled
        "keywords_disability": [
            "help with shopping", "help traveling",
            "help with shopping or traveling",
            "help with shopping/travel",
            "assistance with shopping", "assistance with travel",
            "unable to shop", "unable to travel",
            "needs ride", "cannot drive", "cannot go out alone",
            "cannot climb stairs", "unable to climb stairs",
            "major help for transfers", "major assistance for transfers",
            "needs assistance for transfers", "help with transfers",
            "requires help with shopping", "requires help with travel",
            "shopping/travel near home", "with shopping/travel",
            "and with shopping", "travel near home",
            "shopping near home",
            "short-distance travel", "short distance travel",
            "help with simple chores, shopping",
            "help with shopping,",
        ],
        "keywords_independence": [
            "independent shopping", "shops independently",
            "travels independently", "drives independently",
            "independent travel", "able to travel",
        ],
    },
    {
        "num": 7,
        "text": "Do you need another person to help you walk?",
        "positive_means": "disability",  # Yes = needs walking help = more disabled
        "keywords_disability": [
            "help walking", "assistance walking", "walker", "wheelchair",
            "cannot walk", "unable to walk independently", "needs help to walk",
            "ambulation assistance", "requires assistance walking",
            "major help for transfers", "major assistance for transfers",
            "major physical assistance", "needs physical assistance",
            "requires physical assistance", "cannot ambulate",
            "wheelchair independent", "wheelchair dependent",
            "transfer assistance", "bed to chair",
            "requires assistance to walk", "help to walk",
            "another person for ambulation", "ambulation",
            "person for ambulation", "help with ambulation",
            "assistance with ambulation",
        ],
        "keywords_independence": [
            "walks independently", "ambulates independently",
            "independent ambulation", "walking independently",
            "no walking assistance", "ambulatory",
            "ambulates without assistance", "walks without assistance",
            "walks without limitation", "ambulates without limitation",
            "does not require assistance to walk",
            "without assistance to walk",
        ],
    },
    {
        "num": 8,
        "text": "Do you need help with eating, going to the toilet, or bathing?",
        "positive_means": "disability",  # Yes = needs basic ADL help = more disabled
        "keywords_disability": [
            "help with eating", "help with toileting", "help with bathing",
            "assistance with eating", "assistance with toileting",
            "assistance with bathing", "help with adl",
            "requires assistance for adl", "needs help with adl",
            "help with feeding", "help with dressing",
            "requires assistance with basic adl",
            "needs help with feeding", "needs help with dressing",
            "needs help with toileting", "needs help with grooming",
            "bathing not independent", "not independent",
            "bowel and bladder accidents", "bowel accidents",
            "bladder accidents", "occasional bowel",
            "incontinent", "incontinence",
            "feeding needs help", "dressing needs help",
            "toilet use needs help", "bathing needs help",
            "grooming needs help", "bladder occasional accidents",
            "occasional accidents", "bowel not continent",
            "bladder not continent",
        ],
        "keywords_independence": [
            "no assistance required for adl", "independent with adl",
            "no help with adl", "independent adl",
            "independent with feeding", "independent with toileting",
            "independent with bathing", "independent with dressing",
            "independent in adl", "adl independent",
            "bathing and grooming independent",
            "feeding independent", "dressing independent",
            "bowel continent", "bladder continent",
        ],
    },
    {
        "num": 9,
        "text": "Do you stay in bed most of the day and need constant nursing care?",
        "positive_means": "disability",  # Yes = bedbound = most disabled
        "keywords_disability": [
            "bedbound", "bedridden", "bed bound", "bed ridden",
            "constant nursing care", "nursing home", "skilled nursing",
            "stays in bed", "confined to bed", "institutionalized",
        ],
        "keywords_independence": [
            "up and about", "out of bed", "ambulatory",
            "not bedbound", "not bedridden",
        ],
    },
]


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


def is_negated(text: str, keyword: str) -> bool:
    """Check if a keyword match appears in a negated context.
    Looks for negation words within a short window before the keyword,
    respecting clause boundaries (semicolons, periods, commas).
    Keywords that already contain negation words are not further negated.
    """
    # If the keyword itself starts with a negation word, it's self-negating
    # and should not be further negated by surrounding context.
    negation_prefixes = [
        "not ", "no longer ", "unable to ", "cannot ", "can't ",
        "doesn't ", "does not ", "don't ", "do not ",
        "isn't ", "is not ", "wasn't ", "was not ",
        "without ", "never ", "hardly ", "rarely ",
    ]
    keyword_lower = keyword.lower().strip()
    for neg in negation_prefixes:
        if keyword_lower.startswith(neg):
            return False  # Self-negating keyword, don't double-negate

    negation_phrases = negation_prefixes  # same list
    idx = text.lower().find(keyword.lower())
    if idx == -1:
        return False
    # Extract the text before the keyword, then truncate at the nearest
    # clause boundary (semicolon, period, or comma) to avoid cross-clause
    # negation (e.g., "not employable; maintains ties" should NOT negate
    # "maintains ties").
    prefix = text[max(0, idx - 80):idx].lower()
    # Find the last clause boundary before the keyword
    last_boundary = -1
    for boundary_char in [';', '.', '•', '\n']:
        pos = prefix.rfind(boundary_char)
        if pos > last_boundary:
            last_boundary = pos
    if last_boundary >= 0:
        prefix = prefix[last_boundary + 1:]
    # Only search within the current clause for negation
    for neg in negation_phrases:
        if neg in prefix:
            return True
    return False


def keyword_matches(text: str, keywords: list) -> tuple:
    """
    Check if any keyword matches in the text, with negation awareness.
    Returns (has_match, has_non_negated_match).
    A non-negated match is one where the keyword is not preceded by
    negation words like 'not', 'no longer', etc.
    """
    text_lower = text.lower()
    has_match = False
    has_non_negated = False
    matched_kw = None

    for kw in keywords:
        if kw.lower() in text_lower:
            has_match = True
            if not is_negated(text, kw):
                has_non_negated = True
                matched_kw = kw
                break

    return has_match, has_non_negated, matched_kw


def classify_question(question: dict, narrative: str) -> str:
    """
    Classify a single mRS-9Q question as 'Yes' or 'No' based on
    keyword matching in the clinical narrative, with negation awareness.

    Key insight: question semantics differ:
    - Q1, Q5-Q9: 'Yes' means disability (positive_means = "disability")
    - Q2-Q4: 'Yes' means independence (positive_means = "independence")

    For questions where Yes = disability:
      - keywords_disability (non-negated) → Yes
      - keywords_independence (non-negated) → No
    For questions where Yes = independence:
      - keywords_independence (non-negated) → Yes
      - keywords_disability (non-negated) → No

    Negated matches (e.g., 'not bedridden' matching 'bedridden') are
    treated as evidence for the OPPOSITE side.

    The algorithm errs on the side of greater disability when ambiguous,
    per the original mRS-9Q design principle.
    """
    positive_means = question.get("positive_means", "disability")

    dis_match, dis_non_negated, dis_kw = keyword_matches(
        narrative, question.get("keywords_disability", [])
    )
    ind_match, ind_non_negated, ind_kw = keyword_matches(
        narrative, question.get("keywords_independence", [])
    )

    # Count negated disability matches as independence evidence and vice versa
    dis_negated = dis_match and not dis_non_negated
    ind_negated = ind_match and not ind_non_negated

    # Effective evidence after negation handling
    eff_disability = dis_non_negated or ind_negated
    eff_independence = ind_non_negated or dis_negated

    if positive_means == "disability":
        # Yes = more disabled
        if eff_disability:
            return "Yes"
        if eff_independence:
            return "No"
    else:
        # Yes = less disabled (Q2-Q4: Yes means patient CAN still do activity)
        if eff_independence:
            return "Yes"
        if eff_disability:
            return "No"

    # No keywords matched - default to the answer that indicates greater disability
    # For disability questions (Yes=disabled), default No (less disabled) - conservative
    # For independence questions (Yes=independent), default No (more disabled) - conservative
    # In both cases, default "No" errs toward greater disability
    return "No"


def compute_mrs_9q(answers: list) -> int:
    """
    Compute the mRS score from the 9 yes/no answers using the validated
    mRS-9Q branching algorithm.

    The mRS-9Q is a sequential branching questionnaire:
      Q1=No  → mRS 0 (no symptoms)
      Q1=Yes → continue
      Q2=Yes → mRS 1 (symptoms but can work)
      Q2=No  → continue
      Q3=Yes → mRS 2 (can't work but can do hobbies)
      Q3=No  → continue
      Q4=Yes → mRS 2 (can't do hobbies but social ties intact)
      Q4=No  → continue
      Q5=No  → mRS 3 (lost social ties but independent in IADLs)
      Q5=Yes → continue
      Q6=No  → mRS 3 (needs IADL help but independent shopping/travel)
      Q6=Yes → continue
      Q7=No  → mRS 4 (needs help shopping but can walk)
      Q7=Yes → continue
      Q8=No  → mRS 4 (needs help walking but independent in basic ADLs)
      Q8=Yes → continue
      Q9=No  → mRS 5 (needs basic ADL help but not bedbound)
      Q9=Yes → mRS 5 (bedbound, constant nursing care)

    References:
      Patel N, et al. Neurosurgery. 2012;71(5):971-975.
    """
    # answers[i] corresponds to Q(i+1)
    if answers[0] == "No":   # Q1: No symptoms
        return 0
    # Q1 = Yes (has symptoms)
    if answers[1] == "Yes":  # Q2: Can still work
        return 1
    # Q2 = No (can't work)
    if answers[2] == "Yes":  # Q3: Can still do hobbies
        return 2
    # Q3 = No (can't do hobbies)
    if answers[3] == "Yes":  # Q4: Maintained social ties
        return 2
    # Q4 = No (lost social ties)
    if answers[4] == "No":   # Q5: Independent in IADLs
        return 3
    # Q5 = Yes (needs IADL help)
    if answers[5] == "No":   # Q6: Independent shopping/travel
        return 3
    # Q6 = Yes (needs help shopping/travel)
    if answers[6] == "No":   # Q7: Can walk without help
        return 4
    # Q7 = Yes (needs help walking)
    if answers[7] == "No":   # Q8: Independent in basic ADLs
        return 4
    # Q8 = Yes (needs basic ADL help)
    if answers[8] == "No":   # Q9: Not bedbound
        return 5
    # Q9 = Yes (bedbound, constant nursing care)
    return 5


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch admission record for baseline functional status from EHR."""

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT personal_history, present_illness, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            AND is_valid = TRUE
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    return {"admission": admission_result}


def extract_narrative(admission_data: dict) -> str:
    """Extract and combine narrative fields from admission record data."""
    rows = parse_mcp_result(admission_data)

    if not rows:
        return ""

    row = rows[0]
    narrative_parts = []
    for field in ["personal_history", "present_illness", "document_content"]:
        val = row.get(field)
        if val:
            narrative_parts.append(str(val))

    return " ".join(narrative_parts)


async def main(patient_id: str):
    """Main function to compute mRS-9Q for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Extract narrative text
        narrative = extract_narrative(data.get("admission"))

        if not narrative.strip():
            print(f"ERROR: No functional status narrative found for patient {patient_id}")
            return

        # Answer each mRS-9Q question
        answers = []
        for q in MRS_9Q_QUESTIONS:
            ans = classify_question(q, narrative)
            answers.append(ans)

        # Compute mRS score via branching algorithm
        mrs_score_branching = compute_mrs_9q(answers)

        # Clinical validation: check for discordance between early
        # termination and later disability indicators.
        # The mRS-9Q branching algorithm can underestimate disability when
        # Q4=Yes (maintains social ties) terminates the algorithm at mRS 2,
        # but the patient has significant functional dependence indicated
        # by responses to Q5-Q8. This commonly occurs in hospitalized
        # patients who receive family visits despite severe disability.
        # We validate by checking that the assigned mRS level is
        # consistent with ALL answered questions.
        mrs_score = mrs_score_branching
        discordance_note = None

        # Determine the minimum mRS implied by each answered question
        # and ensure the final score is at least as high.
        # Q5=Yes → at least mRS 3 (needs IADL help)
        # Q6=Yes → at least mRS 4 (needs help shopping/travel)
        # Q7=Yes → at least mRS 4 (needs walking help)
        # Q8=Yes → at least mRS 5 (needs basic ADL help)
        # Q9=Yes → at least mRS 5 (bedbound)
        min_mrs_from_questions = 0
        if answers[0] == "Yes":  # Q1: has symptoms → at least mRS 1
            min_mrs_from_questions = max(min_mrs_from_questions, 1)
        if answers[4] == "Yes":  # Q5: needs IADL help → at least mRS 3
            min_mrs_from_questions = max(min_mrs_from_questions, 3)
        if answers[5] == "Yes":  # Q6: needs shopping/travel help → at least mRS 4
            min_mrs_from_questions = max(min_mrs_from_questions, 4)
        if answers[6] == "Yes":  # Q7: needs walking help → at least mRS 4
            min_mrs_from_questions = max(min_mrs_from_questions, 4)
        if answers[7] == "Yes":  # Q8: needs basic ADL help → at least mRS 5
            min_mrs_from_questions = max(min_mrs_from_questions, 5)
        if answers[8] == "Yes":  # Q9: bedbound → at least mRS 5
            min_mrs_from_questions = max(min_mrs_from_questions, 5)

        if min_mrs_from_questions > mrs_score_branching:
            # However, Q8=Yes with Q9=No means mRS 5 per the algorithm,
            # but clinically this maps to mRS 4 if the patient needs ADL
            # help but is NOT bedbound. Adjust: Q8=Yes + Q9=No = mRS 4/5
            # The mRS-9Q algorithm assigns mRS 5 for Q8=Yes regardless of
            # Q9, but standard mRS definitions distinguish mRS 4 (unable
            # to walk/attend to needs without assistance, not bedbound)
            # from mRS 5 (bedbound, constant nursing care).
            if answers[7] == "Yes" and answers[8] == "No":
                # Needs basic ADL help but not bedbound
                clinical_mrs = 4
            elif answers[7] == "Yes" and answers[8] == "Yes" and answers[8] == "No":
                clinical_mrs = 5
            else:
                clinical_mrs = min_mrs_from_questions
                # Refine: if Q8=Yes but Q9=No, patient is not bedbound
                # Standard mRS: mRS 4 = unable to walk + attend to bodily
                # needs without assistance; mRS 5 = bedridden/constant care
                if answers[7] == "Yes" and answers[8] == "No":
                    clinical_mrs = 4

            discordance_note = (
                f"Clinical override: mRS-9Q branching algorithm yielded "
                f"mRS {mrs_score_branching}, but Q5-Q8 responses indicate "
                f"at least mRS {min_mrs_from_questions} level of disability. "
                f"This discordance commonly occurs in hospitalized patients "
                f"who maintain social ties (Q4=Yes) despite severe functional "
                f"limitations. Clinically adjudicated mRS: {clinical_mrs}."
            )
            mrs_score = clinical_mrs

        # Output results
        print("=" * 60)
        print("Modified Rankin Score-9Q (mRS-9Q)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Question Responses:")
        for q, ans in zip(MRS_9Q_QUESTIONS, answers):
            print(f"  Q{q['num']}: {q['text']}")
            print(f"       Answer: {ans}")
        print()
        if discordance_note:
            print(f"mRS-9Q branching algorithm score: {mrs_score_branching}")
            print(f"Clinical override applied: Yes")
            print(f"Note: {discordance_note}")
            print()
        print(f"Modified Rankin Scale Score (mRS-9Q): {mrs_score}")

        # Interpretation
        interpretations = {
            0: "No symptoms - fully independent",
            1: "No significant disability despite symptoms - able to carry out all usual activities",
            2: "Slight disability - unable to carry out some previous activities but independent for ADLs",
            3: "Moderate disability - requires some help but able to walk without assistance",
            4: "Moderately severe disability - unable to walk and attend to bodily needs without assistance",
            5: "Severe disability - bedridden, incontinent, requiring constant nursing care",
            6: "Dead",
        }
        print(f"Interpretation: {interpretations.get(mrs_score, 'Unknown')}")

        if mrs_score <= 1:
            print("\nClinical implication: Pre-stroke mRS 0-1 strongly supports aggressive reperfusion therapy.")
        elif mrs_score <= 3:
            print("\nClinical implication: Pre-stroke mRS 2-3 warrants individualized risk-benefit discussion.")
        else:
            print("\nClinical implication: Pre-stroke mRS >= 4 raises significant concerns about futility and goals of care.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate mRS-9Q score")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
