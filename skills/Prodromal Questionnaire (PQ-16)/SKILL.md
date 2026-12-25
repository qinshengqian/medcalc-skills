---
name: Prodromal Questionnaire (PQ-16)
description: A 16-item self-report screening tool for ultra-high risk of developing psychosis, assessing perceptual abnormalities, unusual thought content, and negative symptoms.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier for the patient in the EHR database.
outputs:
  - name: total_endorsed
    type: integer
    description: Number of items endorsed (Yes) out of 16.
  - name: distress_score
    type: integer
    description: Sum of distress ratings for endorsed items (0=None, 1=Mild, 2=Moderate, 3=Severe).
  - name: screen_result
    type: string
    description: Positive (≥6 endorsed with distress) or Negative screen for ultra-high risk psychosis.
  - name: feasibility
    type: string
    description: Assessment of whether the patient can reliably complete self-report in current clinical state.
---

# Prodromal Questionnaire (PQ-16)

## Description
The PQ-16 is a brief 16-item self-report screening instrument designed to identify individuals at ultra-high risk (UHR) of developing psychosis. It assesses three symptom domains: perceptual abnormalities, unusual thought content, and negative symptoms. Each item is answered Yes/No, and if Yes, the respondent rates the associated distress (None, Mild, Moderate, or Severe).

## Clinical Use Case
The PQ-16 is used in clinical and research settings to screen for prodromal psychotic symptoms, particularly in help-seeking populations. It is most appropriate when there is diagnostic uncertainty about emerging psychosis or when differentiating mood-congruent psychotic features from primary psychotic pathology. **Important**: The PQ-16 requires sufficient patient insight, cooperation, and cognitive capacity for valid self-report. In acutely agitated, manic, or psychotic patients with poor insight, administration should be deferred until clinical stabilization permits reliable engagement.

## Calculation Steps
1. Query the EHR for examination_report (findings, conclusion, medical_history), diagnostic_record (primary diagnosis), and admission_record (chief complaints, present illness).
2. Assess clinical feasibility based on mental status examination findings (agitation level, insight, psychosis, mania indicators).
3. Map clinical findings to PQ-16 items using keyword-based matching across all clinical text sources:
   a. For each of the 16 PQ-16 items, check for keyword matches in the combined clinical text.
   b. If keywords match, mark the item as endorsed and assign a distress level based on clinical severity (mild/moderate/severe).
   c. If no keywords match, mark the item as not endorsed (distress = none).
4. Calculate scores:
   a. Count the number of items endorsed (Yes) out of 16.
   b. For each endorsed item, assign a distress score: None=0, Mild=1, Moderate=2, Severe=3.
   c. Count endorsed items with at least mild distress.
   d. Sum distress scores across all endorsed items.
   e. Compute domain scores: negative (Item 1), perceptual (Items 2,3,4,6,8,9,12,13,15), unusual_thought (Items 5,10,11,14,16).
5. Apply the screening threshold: ≥6 endorsed items with at least mild distress constitutes a positive screen.
6. If the patient is currently too agitated or lacks capacity for reliable self-report, flag the assessment as deferred and recommend clinician-rated alternatives.

## Interpretation
- **Positive screen (≥6 endorsed with distress)**: Indicates elevated risk for ultra-high risk psychosis; follow-up with structured clinical interview (e.g., SIPS, CAARMS) recommended.
- **Negative screen (<6 endorsed)**: Does not rule out psychosis risk; clinical judgment should prevail, especially if collateral history is suggestive.
- **Not feasible**: In acute mania with psychotic features, self-report instruments may underestimate or misrepresent symptoms due to poor insight, grandiosity, or inability to cooperate. Clinician-rated instruments (YMRS, PANSS, BPRS, CRDPSS) are preferred for acute assessment; PQ-16 should be re-administered after stabilization.

## PQ-16 Items
1. Feel uninterested in things I used to enjoy
2. Often seem to live through events exactly as they happened before (déjà vu)
3. Sometimes smell or taste things that others can't
4. Often hear unusual sounds like banging, clicking, hissing, clapping, or ringing
5. Been confused whether something experienced was real or imaginary
6. Seen faces change before my eyes
7. Get extremely anxious when meeting people for the first time
8. Have seen things that other people apparently can't see
9. Thoughts sometimes so strong that I can almost hear them
10. Sometimes see special meanings in advertisements, shop windows, or arrangement of things
11. Sometimes felt not in control of my own ideas or thoughts
12. Sometimes feel suddenly distracted by distant sounds not normally aware of
13. Have heard things other people can't hear like voices whispering or talking
14. Often feel that others have it in for me
15. Have had the sense that some person or force is around me, even though I could not see anyone
16. Feel that parts of my body have changed or are working differently than before

## How to Run
bash
python "Prodromal Questionnaire (PQ-16)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Ising HK, Veling W, Loewy RL, et al. The validity of the 16-item version of the Prodromal Questionnaire (PQ-16) to screen for ultra high risk of developing psychosis in the general help-seeking population. Schizophrenia Bulletin 2012; 38(6): 1288-96.
- Savill M, D'Ambrosio J, Cannon TD, Loewy RL, et al. Psychosis risk screening in different populations using the Prodromal Questionnaire: A systematic review. Early Intervention in Psychiatry 2018; 12(1): 3-14.