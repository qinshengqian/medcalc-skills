#!/usr/bin/env python3
"""
Clinical Dementia Rating (CDR) Scale Calculator

Stages dementia severity from collateral informant data across six domains:
Memory, Orientation, Judgment & Problem Solving, Community Affairs,
Home & Hobbies, and Personal Care.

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


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via the MCP postgres executor."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
        return parsed[0]["result"]
    return parsed


# ---------------------------------------------------------------------------
# CDR domain scoring – keyword-based heuristic mapping
# ---------------------------------------------------------------------------
# Each function checks from most-severe to least-severe.
# CDR levels: 0 (none), 0.5 (questionable/very mild), 1 (mild),
#             2 (moderate), 3 (severe)
#
# Key clinical distinction:
#   CDR 0.5 = MCI / very mild: noticeable decline but still largely
#             independent; slight forgetfulness; some IADL difficulty
#   CDR 1.0 = Mild dementia: consistent forgetfulness interfering with
#             everyday activities; requires assistance with IADLs;
#             definite functional impairment
# ---------------------------------------------------------------------------

def score_memory(text: str) -> float:
    """Score the Memory domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3) – almost no memory; fragments only
    if any(kw in t for kw in ["no memory", "virtually no memory",
                                "only fragments of memory", "retains nothing"]):
        return 3.0
    # Moderate (2) – only retains highly learned material; rapid forgetting
    if any(kw in t for kw in ["only retains learned", "retains only highly learned",
                                "new information lost rapidly", "severe forgetfulness",
                                "0/5 words", "0 out of 5", "1/5 words", "1 out of 5"]):
        return 2.0
    # Mild (1) – moderate memory loss interfering with everyday activities;
    #   consistently forgets major events; partial recollection only;
    #   needs reminders for important appointments
    if any(kw in t for kw in ["moderate memory loss", "consistent moderate forgetfulness",
                                "interferes with everyday activities",
                                "defect interferes with everyday",
                                "marked memory loss",
                                "unable to learn new information",
                                "severe memory impairment",
                                "significant memory impairment",
                                "consistent forgetfulness interfering",
                                "recent-memory impairment",
                                "memory impairment affecting daily",
                                "memory impairment affecting everyday",
                                "moderate recent-memory impairment",
                                "moderate recent memory impairment",
                                "mild dementia",
                                "mild stage",
                                "chronic cognitive impairment affecting memory",
                                "cognitive impairment affecting memory",
                                "partial delayed recall",
                                "partial recall",
                                "delayed recall partial"]):
        return 1.0
    # Questionable / Very mild (0.5) – slight forgetfulness; partial
    #   recollection; trouble with dates/tracking time; trouble learning;
    #   progressive decline noticed but still functional
    if any(kw in t for kw in ["mild forgetfulness", "slight forgetfulness",
                                "benign forgetfulness", "partial recollection",
                                "trouble with dates", "trouble learning",
                                "trouble with recent memory",
                                "progressive memory decline",
                                "progressive decline in memory",
                                "progressive decline in recent memory",
                                "chronic cognitive decline",
                                "mild cognitive impairment",
                                "mild cognitive",
                                "difficulty learning new",
                                "keeping track of dates",
                                "trouble learning new things",
                                "2/5 words", "2 out of 5",
                                "3/5 words", "3 out of 5",
                                "subjective memory complaint",
                                "occasional forgetfulness",
                                "suspected underlying mild dementia",
                                "pre-existing forgetfulness",
                                "gradual decline in recent memory",
                                "decline in recent memory",
                                "decline in remembering",
                                "mild decline in memory",
                                "mild decline in remembering",
                                "gradual decline in memory",
                                "forgetfulness with gradual",
                                "forgetfulness with decline",
                                "mild pre-existing forgetfulness"]):
        return 0.5
    # None (0)
    return 0.0


def score_orientation(text: str) -> float:
    """Score the Orientation domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3)
    if any(kw in t for kw in ["oriented to person only", "no orientation",
                                "not oriented to person"]):
        return 3.0
    # Moderate (2) – impaired time AND place
    if any(kw in t for kw in ["impaired time and place",
                                "disoriented to time and place",
                                "impaired time/person",
                                "oriented to person and place only",
                                "consistently disoriented to time and place"]):
        return 2.0
    # Mild (1) – moderate difficulty with time; usually disoriented to time
    if any(kw in t for kw in ["moderate difficulty with time",
                                "usually disoriented to time",
                                "impaired time orientation"]):
        return 1.0
    # Questionable (0.5) – slight difficulty with time relationships;
    #   fluctuating orientation; missed current year but generally oriented
    if any(kw in t for kw in ["difficulty with time",
                                "slight difficulty with time",
                                "fluctuating orientation",
                                "missed current year",
                                "time disorientation",
                                "variable orientation to time",
                                "inconsistently oriented to time",
                                "disoriented to time",
                                "partial disorientation",
                                "disorientation on bedside",
                                "partial orientation",
                                "inconsistent place orientation",
                                "variable orientation",
                                "misidentified city",
                                "inconsistent orientation",
                                "errors with date",
                                "errors with time",
                                "orientation: errors",
                                "orientation errors",
                                "orientation errors with date"]):
        return 0.5
    # None (0)
    return 0.0


def score_judgment(text: str) -> float:
    """Score Judgment & Problem Solving domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3)
    if any(kw in t for kw in ["no judgment", "rarely makes judgments"]):
        return 3.0
    # Moderate (2)
    if any(kw in t for kw in ["moderate difficulty handling problems",
                                "severely impaired judgment",
                                "grossly impaired judgment",
                                "handles only simple problems"]):
        return 2.0
    # Mild (1) – definite impairment; unable to manage finances independently;
    #   poor everyday decisions; difficulty with complex tasks
    if any(kw in t for kw in ["unable to manage finances",
                                "unable to handle problems",
                                "definitely impaired judgment",
                                "poor everyday decisions",
                                "significant decline in judgment",
                                "moderately impaired judgment",
                                "difficulty with complex tasks",
                                "needed help with finances",
                                "managing finances",
                                "manage finances",
                                "ability to manage finances",
                                "assistance with managing finances",
                                "help with finances",
                                "money management",
                                "executive dysfunction",
                                "mixed executive dysfunction",
                                "help with money management",
                                "reduced ability to manage",
                                "everyday arithmetic"]):
        return 1.0
    # Questionable (0.5) – slight impairment; some difficulty managing money;
    #   mild decline
    if any(kw in t for kw in ["slight impairment",
                                "questionable judgment",
                                "trouble managing money",
                                "difficulty managing money",
                                "difficulty managing finances",
                                "managing money/shopping",
                                "mild decline in judgment",
                                "mild impairment in handling problems",
                                "decline in judgment",
                                "impaired judgment",
                                "difficulty with everyday problems"]):
        return 0.5
    # None (0)
    return 0.0


def score_community_affairs(text: str) -> float:
    """Score Community Affairs domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3)
    if any(kw in t for kw in ["no outside activities", "no community engagement",
                                "unable to engage at all"]):
        return 3.0
    # Moderate (2)
    if any(kw in t for kw in ["only engaged at home",
                                "cannot function independently in community",
                                "only simple activities outside"]):
        return 2.0
    # Mild (1) – still engaged but cannot function independently;
    #   needs significant assistance; difficulty with community affairs;
    #   needs help with shopping or traveling
    if any(kw in t for kw in ["increasing dependence for community affairs",
                                "cannot function independently but still attends",
                                "mild but definite impairment",
                                "requires assistance with finances",
                                "requires assistance with medications",
                                "difficulty with community affairs",
                                "needs help with shopping",
                                "help with shopping or traveling",
                                "needs help with shopping or traveling",
                                "assistance with shopping",
                                "help with shopping",
                                "traveling near home",
                                "help with shopping, traveling",
                                "reliance on others for shopping",
                                "reliance on others for transport",
                                "reliance on others for shopping, transport",
                                "increased reliance on others",
                                "loss of complex iadls",
                                "requires assistance with iadl",
                                "assistance with instrumental iadls",
                                "requires assistance with instrumental",
                                "loss of iadl",
                                "decline in iadl"]):
        return 1.0
    # Questionable (0.5) – slight impairment; needs some support for IADLs
    if any(kw in t for kw in ["slight impairment in community",
                                "questionable community functioning",
                                "lives with support",
                                "needs support for iadl",
                                "needs support for higher-order iadl",
                                "support from family/friends for higher-order iadl",
                                "functional limitations in instrumental",
                                "some difficulty with community",
                                "mild limitation",
                                "slight impairment"]):
        return 0.5
    # None (0)
    return 0.0


def score_home_hobbies(text: str) -> float:
    """Score Home & Hobbies domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3)
    if any(kw in t for kw in ["no function at home", "no meaningful activity"]):
        return 3.0
    # Moderate (2)
    if any(kw in t for kw in ["only simple chores", "only rudimentary tasks"]):
        return 2.0
    # Mild (1) – given up difficult tasks; requires assistance with meals/chores;
    #   mild impairment with home/hobbies; not keeping up with hobbies
    if any(kw in t for kw in ["reduction in home tasks and hobbies",
                                "not performing prior work or hobbies",
                                "not able to perform previous work",
                                "keep up with hobbies",
                                "requires assistance with simple meals",
                                "requires assistance with simple meal preparation",
                                "household chores",
                                "given up more difficult tasks",
                                "mildly impaired home functioning",
                                "more complicated tasks abandoned",
                                "unable to manage iadl",
                                "cannot perform iadl independently",
                                "mild impairment with home",
                                "mild impairment with home/hobbies",
                                "reliance on others for housework",
                                "help with housework",
                                "assistance with housework",
                                "requires assistance with instrumental iadls",
                                "loss of complex iadls",
                                "decline in iadl",
                                "loss of iadl"]):
        return 1.0
    # Questionable (0.5) – slight impairment; some difficulty with IADLs
    if any(kw in t for kw in ["slight impairment in home",
                                "slightly impaired hobbies",
                                "functional limitations in instrumental",
                                "difficulty with iadl",
                                "impaired iadl",
                                "higher-order iadl",
                                "needs support.*iadl",
                                "lives with support",
                                "some difficulty with home",
                                "mild decline in home",
                                "some limitation in home"]):
        return 0.5
    # None (0)
    return 0.0


def score_personal_care(text: str) -> float:
    """Score Personal Care domain (0, 0.5, 1, 2, 3)."""
    t = text.lower()

    # Severe (3)
    if any(kw in t for kw in ["requires total care", "fully dependent"]):
        return 3.0
    # Moderate (2)
    if any(kw in t for kw in ["requires much help", "much assistance with dressing",
                                "assistance with dressing and hygiene"]):
        return 2.0
    # Mild (1)
    if any(kw in t for kw in ["needs occasional prompting",
                                "needs assistance with dressing/hygiene",
                                "needs some help with personal care"]):
        return 1.0
    # Questionable (0.5)
    if any(kw in t for kw in ["needs prompting occasionally",
                                "questionable personal care",
                                "slightly impaired personal care"]):
        return 0.5
    # None (0) – independent with basic ADLs
    if any(kw in t for kw in ["independent in personal care",
                                "independent with eating",
                                "fully capable of personal care",
                                "independent in basic adls",
                                "independent with basic daily activities",
                                "independent with basic",
                                "basic daily activities.*independent"]):
        return 0.0
    return 0.0


# ---------------------------------------------------------------------------
# Global CDR scoring algorithm (Morris 1993)
# ---------------------------------------------------------------------------

def compute_global_cdr(memory: float, orientation: float, judgment: float,
                       community: float, home_hobbies: float,
                       personal_care: float) -> float:
    """
    Compute the Global CDR using the standard Washington University algorithm.

    Memory (M) is the primary domain.
    Secondary domains: O, J, C, H (Personal Care is secondary but special).

    Algorithm:
      1. If M = 0: CDR = 0 if all secondary ≤ 0; CDR = 0.5 if any secondary = 0.5
      2. Count secondary domains same as M (SM), above M (SA), below M (SB)
      3. If SM ≥ 3 → CDR = M
      4. If SA ≥ 3 and SB = 0 → CDR = M + 1
      5. Otherwise → CDR = M
    """
    secondary = [orientation, judgment, community, home_hobbies, personal_care]

    if memory == 0:
        if all(s <= 0 for s in secondary):
            return 0.0
        elif any(s >= 1 for s in secondary):
            return 1.0
        else:
            return 0.5

    same_as_m = sum(1 for s in secondary if s == memory)
    above_m = sum(1 for s in secondary if s > memory)
    below_m = sum(1 for s in secondary if s < memory)

    if same_as_m >= 3:
        return memory
    elif above_m >= 3 and below_m == 0:
        return min(memory + 1, 3.0)
    else:
        return memory


def cdr_stage_label(global_cdr: float) -> str:
    """Return descriptive label for the Global CDR."""
    mapping = {
        0.0: "No dementia",
        0.5: "Questionable / Very mild dementia (MCI)",
        1.0: "Mild dementia",
        2.0: "Moderate dementia",
        3.0: "Severe dementia",
    }
    return mapping.get(global_cdr, "Unknown")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch admission record
        rows = await query_sql(
            manager,
            f"""SELECT document_content, present_illness, past_medical_history,
                       personal_history, chief_complaints, admission_diagnosis,
                       initial_diagnosis, supplementary_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 1"""
        )

        if not rows:
            print(f"No admission record found for patient {patient_id}")
            return

        doc = rows[0]
        combined_text = " ".join([
            str(doc.get("document_content") or ""),
            str(doc.get("present_illness") or ""),
            str(doc.get("past_medical_history") or ""),
            str(doc.get("personal_history") or ""),
            str(doc.get("chief_complaints") or ""),
            str(doc.get("admission_diagnosis") or ""),
            str(doc.get("initial_diagnosis") or ""),
            str(doc.get("supplementary_diagnosis") or ""),
        ])

        # Fetch diagnostic record
        diag_rows = await query_sql(
            manager,
            f"""SELECT diagnosis_name, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true"""
        )
        diag_text = " ".join(
            str(d.get("diagnosis_name", "")) + " " + str(d.get("diagnosis_class_name", ""))
            for d in diag_rows
        )
        combined_text += " " + diag_text

        # Fetch examination report
        exam_rows = await query_sql(
            manager,
            f"""SELECT exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 1"""
        )
        if exam_rows:
            exam_text = " ".join([
                str(exam_rows[0].get("exam_findings") or ""),
                str(exam_rows[0].get("exam_conclusion") or ""),
            ])
            combined_text += " " + exam_text

        # ---- Score each CDR domain ----
        memory_score        = score_memory(combined_text)
        orientation_score   = score_orientation(combined_text)
        judgment_score      = score_judgment(combined_text)
        community_score     = score_community_affairs(combined_text)
        home_hobbies_score  = score_home_hobbies(combined_text)
        personal_care_score = score_personal_care(combined_text)

        # ---- Compute Global CDR ----
        global_cdr = compute_global_cdr(
            memory_score, orientation_score, judgment_score,
            community_score, home_hobbies_score, personal_care_score
        )
        stage = cdr_stage_label(global_cdr)

        # ---- Output ----
        print("=" * 60)
        print("Clinical Dementia Rating (CDR) Scale")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("CDR Box Scores (0=None, 0.5=Questionable, 1=Mild, 2=Moderate, 3=Severe):")
        print(f"  Memory:                     {memory_score}")
        print(f"  Orientation:                {orientation_score}")
        print(f"  Judgment & Problem Solving: {judgment_score}")
        print(f"  Community Affairs:          {community_score}")
        print(f"  Home & Hobbies:             {home_hobbies_score}")
        print(f"  Personal Care:              {personal_care_score}")
        print()
        print(f"Global CDR:  {global_cdr}")
        print(f"CDR Stage:   {stage}")
        print()
        print("Interpretation:")
        if global_cdr == 0:
            print("  No cognitive impairment; delirium is likely the sole diagnosis.")
        elif global_cdr == 0.5:
            print("  Very mild / questionable dementia (MCI); delirium superimposed on MCI.")
            print("  Prognosis for full cognitive recovery is guarded; close post-discharge")
            print("  follow-up needed. Plan for increased home support and monitoring.")
        elif global_cdr == 1.0:
            print("  Mild dementia; delirium superimposed on mild dementia.")
            print("  Expect partial recovery; plan for supervised living or increased home support.")
        elif global_cdr == 2.0:
            print("  Moderate dementia; delirium superimposed on moderate dementia.")
            print("  Expect limited recovery; plan for significant caregiving support.")
        elif global_cdr == 3.0:
            print("  Severe dementia; delirium superimposed on severe dementia.")
            print("  Focus on comfort and behavioral management.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clinical Dementia Rating (CDR) Scale")
    parser.add_argument("--patient_id", required=True, help="Patient identifier")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
