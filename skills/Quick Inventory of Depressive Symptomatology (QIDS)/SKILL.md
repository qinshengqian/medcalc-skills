---
name: Quick Inventory of Depressive Symptomatology (QIDS)
description: A 16-item self-report instrument measuring the severity of depressive symptoms across 9 core DSM domains (sad mood, sleep disturbance, weight/appetite change, concentration, self-view, suicidal ideation, interest, energy, psychomotor changes) with total scores ranging from 0-27.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: qids_total
    type: integer
    description: Total QIDS score (0-27), derived from the worst-scoring item in each of the sleep, weight/appetite, and psychomotor domains plus the remaining 6 individual domains
  - name: severity
    type: string
    description: Depression severity category based on total score (None 0-5, Mild 6-10, Moderate 11-15, Severe 16-20, Very Severe 21-27)
---

# Quick Inventory of Depressive Symptomatology (QIDS)

## Description
The Quick Inventory of Depressive Symptomatology (QIDS) is a 16-item rating instrument designed to assess the severity of depressive symptoms in adults. It covers all 9 core symptom domains required for a DSM diagnosis of major depressive episode. Each item is scored 0-3, and the scoring algorithm selects the most severe item within the sleep (4 items), weight/appetite (4 items), and psychomotor (2 items) domains, yielding a total score range of 0-27.

## Clinical Use Case
The QIDS is used to establish a baseline measure of depressive symptom severity and to track treatment response over time. It is appropriate for patients with confirmed or suspected major depressive disorder. It provides a standardized, reproducible measure that captures the full range of depressive symptoms, making it ideal for serial monitoring.

## Calculation Steps
1. Retrieve patient clinical data from the EHR (admission records, examination reports, diagnostic records).
2. Score each of the 16 QIDS items on a 0-3 scale based on documented symptom descriptions:
   - Item 1: Sleep onset insomnia (0=no difficulty; 1=>30 min ≤half nights; 2=>30 min >half nights; 3=>60 min >half nights)
   - Item 2: Mid-nocturnal insomnia (0=no waking; 1=restless light sleep; 2=wake ≥once but go back; 3=wake >once and stay awake ≥20 min)
   - Item 3: Early morning awakening (0=≤30 min before needed; 1=>30 min >half time but go back; 2=≥1 hour before but go back; 3=≥1 hour before and can't go back)
   - Item 4: Hypersomnia (0=≤8 hrs; 1=≤10 hrs; 2=≤12 hrs; 3=>12 hrs)
   - Item 5: Sad mood (0=not sad; 1=<half time; 2=>half time; 3=nearly all the time)
   - Item 6: Decreased appetite (0=no change; 1=somewhat less; 2=much less, personal effort; 3=rarely eat, extreme effort)
   - Item 7: Increased appetite (0=no change; 1=eat more frequently; 2=regularly eat more; 3=driven to overeat)
   - Item 8: Weight decrease (0=no change; 1=slight weight loss; 2=≥2 lbs/1 kg; 3=≥5 lbs/2 kg)
   - Item 9: Weight increase (0=no change; 1=slight gain; 2=≥2 lbs/1 kg; 3=≥5 lbs/2 kg)
   - Item 10: Concentration/decision making (0=no change; 1=occasionally indecisive; 2=struggle most of time; 3=cannot read/make minor decisions)
   - Item 11: Self-view (0=equally worthwhile; 1=more self-blaming; 2=cause problems for others; 3=constantly think of defects)
   - Item 12: Suicidal ideation (0=no thoughts; 1=life empty/worth living?; 2=think of suicide several times/week; 3=think of suicide several times/day or plan/attempts)
   - Item 13: Interest (0=no change; 1=less interested; 2=interest in only 1-2 activities; 3=virtually no interest)
   - Item 14: Energy/fatigue (0=no change; 1=tired more easily; 2=big effort for daily activities; 3=cannot carry out daily activities)
   - Item 15: Psychomotor agitation (0=no change; 1=fidgety/restless; 2=must move most of time; 3=unable to sit still >few min)
   - Item 16: Psychomotor retardation (0=usual speed; 1=slower; 2=several seconds to answer; 3=unable to answer without great difficulty)
3. Compute 9 core domain scores:
   - Sleep domain = max(items 1, 2, 3, 4)
   - Weight/appetite domain = max(items 6, 7, 8, 9)
   - Psychomotor domain = max(items 15, 16)
   - Sad mood = item 5
   - Concentration = item 10
   - Self-view = item 11
   - Suicidal ideation = item 12
   - Interest = item 13
   - Energy = item 14
4. Sum all 9 domain scores for total QIDS score (0-27).
5. Classify severity: 0-5=None; 6-10=Mild; 11-15=Moderate; 16-20=Severe; 21-27=Very Severe.

## Interpretation
- **0-5**: No depressive symptoms (within normal range)
- **6-10**: Mild depression
- **11-15**: Moderate depression
- **16-20**: Severe depression
- **21-27**: Very severe depression

A reduction of ≥5 points on the QIDS is generally considered a clinically meaningful response to treatment. Remission is typically defined as a score ≤5.

## References
- Rush AJ, Trivedi MH, Ibrahim HM, et al. The 16-Item Quick Inventory of Depressive Symptomatology (QIDS), Clinician Rating (QIDS-C), and Self-Report (QIDS-SR): A Psychometric Evaluation in Patients with Chronic Major Depression. Biol Psychiatry. 2003;54(5):573-583.
- Rush AJ, Trivedi MH, Wisniewski SR, et al. Acute and Longer-Term Outcomes in Depressed Outpatients Requiring One or Several Treatment Steps: A STAR*D Report. Am J Psychiatry. 2006;163(11):1905-1917.

## How to Run

python "Quick Inventory of Depressive Symptomatology (QIDS)/scripts/main.py" --patient_id <PATIENT_ID>
