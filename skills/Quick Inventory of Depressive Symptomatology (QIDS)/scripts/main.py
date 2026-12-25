#!/usr/bin/env python3
"""
Quick Inventory of Depressive Symptomatology (QIDS) Calculator

A 16-item self-report instrument measuring the severity of depressive symptoms
across 9 core DSM domains. Total score ranges from 0-27.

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


def parse_mcp_result(raw_result):
    """
    Parse the result from MCP manager.execute().
    The manager returns a JSON string in the format:
    [{"sql_id": 0, "result": [{...}, ...]}]
    We need to extract the list of row dicts from the "result" key.
    """
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_result

    # parsed is a list of {"sql_id": ..., "result": [...]}
    rows = []
    if isinstance(parsed, list):
        for entry in parsed:
            if isinstance(entry, dict) and "result" in entry:
                result_list = entry["result"]
                if isinstance(result_list, list):
                    rows.extend(result_list)
            elif isinstance(entry, dict):
                rows.append(entry)
    elif isinstance(parsed, dict) and "result" in parsed:
        result_list = parsed["result"]
        if isinstance(result_list, list):
            rows.extend(result_list)
    return rows


def extract_text_from_rows(rows):
    """Extract all text values from a list of row dicts."""
    text_parts = []
    for row in rows:
        if isinstance(row, dict):
            for v in row.values():
                if v and isinstance(v, str) and v.strip():
                    text_parts.append(v.strip())
    return " ".join(text_parts).lower()


async def get_patient_data(patient_id: str, manager: MCPManager) -> str:
    """Retrieve patient clinical data from the EHR and return combined text."""

    # Query admission_record
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT chief_complaints, present_illness, past_medical_history,
                       personal_history, admission_diagnosis, initial_diagnosis,
                       document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 3
            """
        }
    )

    # Query examination_report
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    # Parse results using the correct format
    admission_rows = parse_mcp_result(admission_result)
    exam_rows = parse_mcp_result(exam_result)

    # Combine all text
    all_text_parts = []
    all_text_parts.append(extract_text_from_rows(admission_rows))
    all_text_parts.append(extract_text_from_rows(exam_rows))

    return " ".join(all_text_parts)


def score_qids_items(clinical_text: str) -> dict:
    """
    Score each of the 16 QIDS items on a 0-3 scale based on documented symptom descriptions.

    QIDS Item Scoring Criteria:
    - Item 1: Sleep onset insomnia (0=no difficulty; 1=>30 min <=half nights; 2=>30 min >half nights; 3=>60 min >half nights)
    - Item 2: Mid-nocturnal insomnia (0=no waking; 1=restless light sleep; 2=wake >=once but go back; 3=wake >once and stay awake >=20 min)
    - Item 3: Early morning awakening (0=<=30 min before needed; 1=>30 min >half time but go back; 2=>=1 hour before but go back; 3=>=1 hour before and can't go back)
    - Item 4: Hypersomnia (0=<=8 hrs; 1=<=10 hrs; 2=<=12 hrs; 3=>12 hrs)
    - Item 5: Sad mood (0=not sad; 1=<half time; 2=>half time; 3=nearly all the time)
    - Item 6: Decreased appetite (0=no change; 1=somewhat less; 2=much less, personal effort; 3=rarely eat, extreme effort)
    - Item 7: Increased appetite (0=no change; 1=eat more frequently; 2=regularly eat more; 3=driven to overeat)
    - Item 8: Weight decrease (0=no change; 1=slight weight loss; 2=>=2 lbs/1 kg; 3=>=5 lbs/2 kg)
    - Item 9: Weight increase (0=no change; 1=slight gain; 2=>=2 lbs/1 kg; 3=>=5 lbs/2 kg)
    - Item 10: Concentration/decision making (0=no change; 1=occasionally indecisive; 2=struggle most of time; 3=cannot read/make minor decisions)
    - Item 11: Self-view (0=equally worthwhile; 1=more self-blaming; 2=cause problems for others; 3=constantly think of defects)
    - Item 12: Suicidal ideation (0=no thoughts; 1=life empty/worth living?; 2=think of suicide several times/week; 3=think of suicide several times/day or plan/attempts)
    - Item 13: Interest (0=no change; 1=less interested; 2=interest in only 1-2 activities; 3=virtually no interest)
    - Item 14: Energy/fatigue (0=no change; 1=tired more easily; 2=big effort for daily activities; 3=cannot carry out daily activities)
    - Item 15: Psychomotor agitation (0=no change; 1=fidgety/restless; 2=must move most of time; 3=unable to sit still >few min)
    - Item 16: Psychomotor retardation (0=usual speed; 1=slower; 2=several seconds to answer; 3=unable to answer without great difficulty)
    """

    items = {}
    t = clinical_text

    # Item 1: Sleep onset insomnia
    if re.search(r'(>=?|≥|at least)\s*60\s*min', t) and re.search(r'(most|>half|majority)', t):
        items[1] = 3
    elif re.search(r'(>=?|≥|at least)\s*30\s*min', t) and re.search(r'(most|>half|majority)', t):
        items[1] = 2
    elif re.search(r'(>=?|≥|at least)\s*30\s*min', t):
        items[1] = 1
    elif re.search(r'(no|denies?)\s+(difficulty|problem|trouble).*(falling|onset).*(asleep|sleep)', t):
        items[1] = 0
    else:
        items[1] = 0

    # Item 2: Mid-nocturnal insomnia
    if re.search(r'(wake|awake).*>(\s*|\s?)once.*(stay|remain|unable.*back)', t):
        items[2] = 3
    elif re.search(r'(wake|awake).*(at least once|≥\s*once|>=\s*once).*(return|go.*back|fall.*back)', t) or \
         re.search(r'(wakes?|awaken).*(once nightly|nightly).*(return|back)', t):
        items[2] = 2
    elif re.search(r'(restless|light sleep|fragmented)', t) and not re.search(r'(wake|awake)', t):
        items[2] = 1
    elif re.search(r'(no|denies?).*(night|mid.*night|nocturnal).*(wake|awake|insomnia)', t):
        items[2] = 0
    else:
        items[2] = 0

    # Item 3: Early morning awakening
    if re.search(r"(>=?|≥|at least)\s*1\s*(hour|hr).*(before).*(can'?t|cannot|unable).*(back|sleep)", t):
        items[3] = 3
    elif re.search(r'(>=?|≥|at least)\s*1\s*(hour|hr).*(before).*(back|return)', t):
        items[3] = 2
    elif re.search(r'(>=?|≥|at least|>)\s*30\s*min.*(before).*(back|return)', t):
        items[3] = 1
    elif re.search(r'(denies?|no).*(early morning|early.*awake)', t):
        items[3] = 0
    else:
        items[3] = 0

    # Item 4: Hypersomnia
    if re.search(r'\b(no|denies?)\b.*\b(hypersomnia|oversleep|excessive sleep)\b', t):
        items[4] = 0
    elif re.search(r'(>\s*12|>=?\s*13)\s*(hour|hr)', t):
        items[4] = 3
    elif re.search(r'\b(hypersomnia|oversleep|excessive sleep)\b', t) and re.search(r'1[012]\s*(hour|hr)', t):
        items[4] = 2
    elif re.search(r'\b(hypersomnia|oversleep)\b', t):
        items[4] = 1
    else:
        items[4] = 0

    # Item 5: Sad mood
    if re.search(r'(nearly all|constantly|all day|always).*(sad|down|depress|low mood)', t):
        items[5] = 3
    elif re.search(r'(most|>half|majority|most days).*(sad|down|depress|low mood)', t) or \
         re.search(r'(sad|down|depress|low mood).*(most|>half|most days)', t):
        items[5] = 2
    elif re.search(r'(sad|down|depress|low mood).*(<half|some|occasionally|less than half)', t):
        items[5] = 1
    elif re.search(r'(no|denies?).*(sad|down|depress|low mood)', t):
        items[5] = 0
    else:
        items[5] = 0

    # Item 6: Decreased appetite
    if re.search(r'(rarely eat|extreme effort|unable to eat|cannot eat)', t):
        items[6] = 3
    elif re.search(r'(much less|significantly decreased|markedly decreased).*(appetite|eat)', t):
        items[6] = 2
    elif re.search(r'(decreased appetite|somewhat less|reduced appetite|loss of appetite|poor appetite)', t):
        items[6] = 1
    elif re.search(r'(no change|normal).*(appetite)', t):
        items[6] = 0
    else:
        items[6] = 0

    # Item 7: Increased appetite
    if re.search(r'(driven to overeat|compulsive eat|binge)', t):
        items[7] = 3
    elif re.search(r'(regularly eat more|frequently eat more)', t):
        items[7] = 2
    elif re.search(r'(eat more frequently|increased appetite|more hungry)', t):
        items[7] = 1
    else:
        items[7] = 0

    # Item 8: Weight decrease
    if re.search(r'(>=?|≥|at least)\s*(5\s*lbs?|2\s*kg)', t):
        items[8] = 3
    elif re.search(r'(>=?|≥|at least)\s*(2\s*lbs?|1\s*kg)', t):
        items[8] = 2
    elif re.search(r'(slight|some|minor).*(weight loss|lost weight)', t) or \
         re.search(r'(weight loss|lost weight).*(slight|some|minor)', t):
        items[8] = 1
    elif re.search(r'(no change|stable).*(weight)', t):
        items[8] = 0
    else:
        items[8] = 0

    # Item 9: Weight increase
    if re.search(r'(>=?|≥|at least)\s*(5\s*lbs?|2\s*kg).*(gain)', t):
        items[9] = 3
    elif re.search(r'(>=?|≥|at least)\s*(2\s*lbs?|1\s*kg).*(gain)', t):
        items[9] = 2
    elif re.search(r'(slight|some).*(weight gain|gained weight)', t):
        items[9] = 1
    else:
        items[9] = 0

    # Item 10: Concentration/decision making
    # Use proximity-limited matching (.{0,30}) to prevent cross-sentence false positives
    # Check specific severity modifiers first
    if re.search(r'(cannot|unable).{0,30}(concentrat|read|decision|focus)', t) or \
       re.search(r'(concentrat|focus|attention).{0,15}(cannot|unable|severely)', t):
        items[10] = 3
    elif re.search(r'(moderately|significant).{0,30}(impaired|difficulty).{0,30}(concentrat|focus|attention)', t) or \
         re.search(r'(concentrat|focus|attention).{0,30}(moderately|significant).{0,20}(impaired|difficulty)', t):
        items[10] = 2
    elif re.search(r'(mildly impaired|mild.{0,10}difficulty|occasionally indecisive|some difficulty).{0,30}(concentrat|focus|attention)', t) or \
         re.search(r'(concentrat|focus|attention).{0,15}(mildly impaired|mild)', t) or \
         re.search(r'(difficulty|problem).{0,20}(concentrat|focus|attention)', t) or \
         re.search(r'(concentrat|focus|attention).{0,15}(difficulty|problem|impaired)', t):
        items[10] = 1
    elif re.search(r'(no change|normal).{0,20}(concentrat|focus|attention)', t):
        items[10] = 0
    else:
        items[10] = 0

    # Item 11: Self-view
    if re.search(r'(constantly|always|preoccupied).{0,30}(defect|worthless|self.blame|guilt)', t):
        items[11] = 3
    elif re.search(r'(cause problems for others|burden to others|not as worthwhile)', t):
        items[11] = 2
    elif re.search(r'(self.blame|self.worth|low self.worth|guilt|blaming|more self.blaming|frequent.{0,15}self.blame)', t):
        items[11] = 1
    elif re.search(r'(equally worthwhile|good self|normal self)', t):
        items[11] = 0
    else:
        items[11] = 0

    # Item 12: Suicidal ideation
    # Check denial patterns FIRST to avoid cross-sentence false positives
    # Must check denial before any positive patterns
    has_denial = (
        re.search(r'(denies?|denied|no)\s+(suicid|self.?harm|thoughts?\s+(of\s+)?(death|dying|harm|homicid))', t) or
        re.search(r'(without)\s+(suicid|self.?harm)', t) or
        re.search(r'(suicid).*(risk|assessment).*(low|negative|none|minimal)', t) or
        re.search(r'(no|without)\s+(suicid|ideation|thoughts?\s+of\s+(death|self))', t) or
        re.search(r'(denies?|no)\s+(thoughts?\s+(of|about)\s+(death|dying|self.?harm|harm|suicide))', t)
    )
    if has_denial:
        items[12] = 0
    elif re.search(r'(suicid).*(plan|attempt)', t) or \
         re.search(r'(suicid).*(ideation|thought).*(several times.*day|daily)', t):
        items[12] = 3
    elif re.search(r'(suicid).*(ideation|thought).*(several times.*week|frequent)', t):
        items[12] = 2
    elif re.search(r'(life.*empty|worth living|question.*worth)', t) or \
         re.search(r'(suicid).*(ideation|thought)', t):
        items[12] = 1
    else:
        items[12] = 0

    # Item 13: Interest
    if re.search(r'(virtually no|complete.*loss|no interest|total.*loss).*(interest|pleasure|anhedonia)', t):
        items[13] = 3
    elif re.search(r'(markedly reduced|significant.*reduc|only 1.?2|little interest).*(interest|pleasure|anhedonia)', t) or \
         re.search(r'(interest|pleasure|anhedonia).*(markedly reduced|significant.*reduc)', t):
        items[13] = 2
    elif re.search(r'(less interest|somewhat reduced|mild.*reduc).*(interest|pleasure|anhedonia)', t):
        items[13] = 1
    elif re.search(r'(no change|normal).*(interest|pleasure)', t):
        items[13] = 0
    else:
        items[13] = 0

    # Item 14: Energy/fatigue
    if re.search(r'(cannot|unable).*(carry out|complete|do).*(daily|activities|tasks)', t):
        items[14] = 3
    elif re.search(r'(big effort|great effort).*(daily|activities|tasks|chores)', t) or \
         re.search(r'(low energy|fatigue).*(daily|activities|tasks|chores)', t) or \
         re.search(r'(struggle|difficulty).*(carry out|do|complete).*(daily|activities|tasks|chores)', t):
        items[14] = 2
    elif re.search(r'(tired more easily|fatigue|low energy)', t):
        items[14] = 1
    elif re.search(r'(no change|normal).*(energy|fatigue)', t):
        items[14] = 0
    else:
        items[14] = 0

    # Item 15: Psychomotor agitation
    if re.search(r'(unable to sit still|cannot sit|extreme restlessness)', t):
        items[15] = 3
    elif re.search(r'(must move|constant movement|pacing|unable to stay still).*(most|always)', t):
        items[15] = 2
    elif re.search(r'(fidgety|restless|mild restlessness|mild.*agitat|fidgeting)', t):
        items[15] = 1
    elif re.search(r'(no|denies?).*(agitat|restless|fidget)', t):
        items[15] = 0
    else:
        items[15] = 0

    # Item 16: Psychomotor retardation
    if re.search(r'unable to answer|extreme slowing|cannot respond|severe retardation', t):
        items[16] = 3
    elif re.search(r'several seconds to answer|slow.*respond|obvious slowing', t):
        items[16] = 2
    elif re.search(r'(slower|slowed|mild slowing|mild retardation)', t):
        items[16] = 1
    elif re.search(r'(no slowing|usual speed|normal speed|no retardation)', t):
        items[16] = 0
    else:
        items[16] = 0

    return items


def compute_qids(items: dict) -> dict:
    """
    Compute 9 core domain scores and total QIDS score.

    Domain scoring:
    - Sleep domain = max(items 1, 2, 3, 4)
    - Weight/appetite domain = max(items 6, 7, 8, 9)
    - Psychomotor domain = max(items 15, 16)
    - Sad mood = item 5
    - Concentration = item 10
    - Self-view = item 11
    - Suicidal ideation = item 12
    - Interest = item 13
    - Energy = item 14

    Total = sum of all 9 domain scores (0-27)
    """

    sleep_domain = max(items[1], items[2], items[3], items[4])
    weight_appetite_domain = max(items[6], items[7], items[8], items[9])
    psychomotor_domain = max(items[15], items[16])

    sad_mood = items[5]
    concentration = items[10]
    self_view = items[11]
    suicidal_ideation = items[12]
    interest = items[13]
    energy = items[14]

    total = (sleep_domain + weight_appetite_domain + psychomotor_domain +
             sad_mood + concentration + self_view + suicidal_ideation +
             interest + energy)

    # Severity classification
    if total <= 5:
        severity = "None"
    elif total <= 10:
        severity = "Mild"
    elif total <= 15:
        severity = "Moderate"
    elif total <= 20:
        severity = "Severe"
    else:
        severity = "Very Severe"

    return {
        "items": items,
        "domains": {
            "sleep_domain": sleep_domain,
            "weight_appetite_domain": weight_appetite_domain,
            "psychomotor_domain": psychomotor_domain,
            "sad_mood": sad_mood,
            "concentration": concentration,
            "self_view": self_view,
            "suicidal_ideation": suicidal_ideation,
            "interest": interest,
            "energy": energy,
        },
        "qids_total": total,
        "severity": severity,
    }


async def main(patient_id: str):
    """Main function to compute QIDS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve patient clinical data
        clinical_text = await get_patient_data(patient_id, manager)

        if not clinical_text.strip():
            print(f"No clinical data found for patient_id: {patient_id}")
            return

        # Step 2: Score each of the 16 QIDS items
        items = score_qids_items(clinical_text)

        # Step 3: Compute domain scores and total QIDS
        result = compute_qids(items)

        # Step 4: Output results
        print("=" * 60)
        print("Quick Inventory of Depressive Symptomatology (QIDS)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Item Scores (0-3 each):")

        item_labels = {
            1: "Sleep onset insomnia",
            2: "Mid-nocturnal insomnia",
            3: "Early morning awakening",
            4: "Hypersomnia",
            5: "Sad mood",
            6: "Decreased appetite",
            7: "Increased appetite",
            8: "Weight decrease",
            9: "Weight increase",
            10: "Concentration/decision making",
            11: "Self-view",
            12: "Suicidal ideation",
            13: "Interest",
            14: "Energy/fatigue",
            15: "Psychomotor agitation",
            16: "Psychomotor retardation",
        }

        for i in range(1, 17):
            print(f"  Item {i:2d} ({item_labels[i]}): {items[i]}")

        print()
        print("Domain Scores (used for total):")
        domain_labels = {
            "sleep_domain": "Sleep (max of items 1-4)",
            "weight_appetite_domain": "Weight/appetite (max of items 6-9)",
            "psychomotor_domain": "Psychomotor (max of items 15-16)",
            "sad_mood": "Sad mood (item 5)",
            "concentration": "Concentration (item 10)",
            "self_view": "Self-view (item 11)",
            "suicidal_ideation": "Suicidal ideation (item 12)",
            "interest": "Interest (item 13)",
            "energy": "Energy (item 14)",
        }
        for domain, score in result["domains"].items():
            print(f"  {domain_labels.get(domain, domain):45s}: {score}")

        print()
        print(f"QIDS Total Score: {result['qids_total']} / 27")
        print(f"Severity: {result['severity']}")
        print()

        # Interpretation
        if result['qids_total'] <= 5:
            interp = "No clinically significant depressive symptoms. No treatment indicated based on symptoms alone."
        elif result['qids_total'] <= 10:
            interp = "Mild depression. Consider watchful waiting, psychotherapy, or low-intensity intervention."
        elif result['qids_total'] <= 15:
            interp = "Moderate depression. Active treatment recommended (psychotherapy and/or pharmacotherapy)."
        elif result['qids_total'] <= 20:
            interp = "Severe depression. Combination treatment (pharmacotherapy + psychotherapy) strongly recommended."
        else:
            interp = "Very severe depression. Intensive treatment warranted; consider specialist referral."

        print(f"Clinical Interpretation: {interp}")
        print(f"Remission Threshold: Score <= 5")
        print(f"Clinically Meaningful Response: >=5 point reduction from baseline")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Quick Inventory of Depressive Symptomatology (QIDS) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
