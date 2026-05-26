---
name: Anticholinergic Cognitive Burden (ACB) Scale
description: Assesses cumulative anticholinergic and sedating burden of a patient's medication regimen, quantifying risk of cognitive impairment, delirium, and falls in older adults.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR for medication data
outputs:
  - name: total_acb_score
    type: integer
    description: Sum of individual drug ACB scores (0-3 per drug); total ≥3 indicates clinically significant anticholinergic burden
  - name: medication_scores
    type: string
    description: Detailed list of each identified medication and its individual ACB score
  - name: risk_level
    type: string
    description: Interpretation of cumulative anticholinergic burden (Low/Moderate/High)
---

# Anticholinergic Cognitive Burden (ACB) Scale

## Description
The Anticholinergic Cognitive Burden (ACB) Scale is a validated tool that ranks medications according to their anticholinergic potency on a scale from 1 to 3. The total ACB score is the sum of individual drug scores and reflects cumulative anticholinergic burden. Higher scores are associated with increased risk of cognitive decline, delirium, falls, and mortality in older adults.

## Clinical Use Case
Used in geriatric patients to identify and quantify anticholinergic and sedating medication burden, particularly when evaluating fall risk, cognitive impairment, or functional decline. Essential for medication review and deprescribing decisions.

## Calculation Steps
1. Identify all current medications from the patient's medication list (EHR order_inpatient table and clinical narrative from examination_report).
2. For each medication, assign an ACB score:
   - **Score 1**: Possible anticholinergic effect based on in vitro evidence (e.g., trazodone, furosemide, digoxin, warfarin, ranitidine)
   - **Score 2**: Definite anticholinergic effect with less potent clinical anticholinergic effects (e.g., carbamazepine, cyclobenzaprine, loratadine)
   - **Score 3**: Definite clinically significant anticholinergic effect (e.g., oxybutynin, diphenhydramine, amitriptyline, paroxetine, quetiapine, olanzapine, chlorpromazine, clozapine, promethazine)
   - **Score 0**: No known anticholinergic properties
3. Sum all individual drug scores for the total ACB score.
4. Interpret the total score for risk stratification.

## Interpretation
| Total ACB Score | Risk Level | Clinical Significance |
|----------------|------------|----------------------|
| 0 | Low | No significant anticholinergic burden |
| 1-2 | Moderate | Some anticholinergic burden; consider alternatives if feasible |
| ≥3 | High | Clinically significant burden associated with cognitive impairment and increased fall risk; deprescribing recommended |

A total ACB score ≥3 has been consistently associated with adverse outcomes including cognitive impairment, delirium, and falls in older adults.

## References
- Boustani M, et al. J Am Geriatr Soc. 2008;56(4):727-732.
- Salahudeen MS, et al. Drugs Aging. 2015;32(1):5-18.
- Rudolph JL, et al. J Am Geriatr Soc. 2008;56(7):1333-1341.

## How to Run
bash
python "Anticholinergic Cognitive Burden (ACB) Scale/scripts/main.py" --patient_id <PATIENT_ID>
