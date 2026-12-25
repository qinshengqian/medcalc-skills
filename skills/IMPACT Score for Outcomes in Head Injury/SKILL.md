---
name: IMPACT Score for Outcomes in Head Injury
description: Predicts 6-month mortality and unfavorable outcomes after moderate to severe traumatic brain injury (TBI) using core, extended, and lab models.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: core_score
    type: integer
    description: IMPACT Core Model score based on age, motor GCS, and pupillary reactivity
  - name: core_mortality
    type: float
    description: Predicted 6-month mortality probability from Core Model
  - name: core_unfavorable
    type: float
    description: Predicted 6-month unfavorable outcome (Glasgow Outcome Scale 1-3) probability from Core Model
  - name: extended_score
    type: integer
    description: IMPACT Extended Model score incorporating CT findings
  - name: extended_mortality
    type: float
    description: Predicted 6-month mortality probability from Extended Model
  - name: extended_unfavorable
    type: float
    description: Predicted 6-month unfavorable outcome probability from Extended Model
  - name: full_score
    type: integer
    description: IMPACT Full (Lab) Model score incorporating laboratory values
  - name: full_mortality
    type: float
    description: Predicted 6-month mortality probability from Full Model
  - name: full_unfavorable
    type: float
    description: Predicted 6-month unfavorable outcome probability from Full Model
---

# IMPACT Score for Outcomes in Head Injury

## Description
The IMPACT (International Mission on Prognosis and Analysis of Clinical Trials) Score predicts 6-month mortality and unfavorable outcomes (Glasgow Outcome Scale 1-3) after moderate to severe traumatic brain injury (TBI). It uses three progressively more detailed models:

1. **Core Model**: Age, GCS Motor Score, Pupillary Reactivity
2. **Extended Model**: Core + CT findings (IVH, basal cistern compression, midline shift)
3. **Lab Model**: Extended + Laboratory values (Hemoglobin, Glucose)

## Clinical Use Case
Use for patients ≥14 years old with GCS ≤12 (moderate and severe TBI). Use data from the first 24 hours of admission. This score is designed for population-level prognostication and should NOT be used alone for individual clinical decision-making such as withholding aggressive therapies.

## Calculation Steps

### Core Model
1. **Age points**: Linear transform based on age (min 0, capped at 10)
2. **Motor points**: 7 minus GCS Motor Score (higher = worse)
3. **Pupil points**: 0 if both reactive, 2 if any nonreactive
4. **Core Score** = Age points + Motor points + Pupil points
5. Apply logistic regression for mortality and unfavorable outcome probabilities

### Extended Model
1. Start with Core Score
2. Add CT points: IVH (+2), Basal cistern compression (+2), Midline shift (+1)
3. **Extended Score** = Core Score + CT points
4. Apply logistic regression for probabilities

### Lab (Full) Model
1. Start with Extended Score
2. Add Lab points: Hemoglobin <13 g/dL (+1), Glucose >144 mg/dL (+1)
3. **Full Score** = Extended Score + Lab points
4. Apply logistic regression for probabilities

## Interpretation
- Higher scores indicate worse prognosis
- Mortality and unfavorable outcome probabilities are derived from logistic regression
- Results should be discussed in the context of the individual patient and used as one component of shared decision-making with families

## How to Run
bash
python "IMPACT Score for Outcomes in Head Injury/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Steyerberg EW, et al. Predicting outcome after traumatic brain injury: development and international validation of prognostic scores based on admission characteristics. PLoS Med. 2008;5(8):e165.
- MRC CRASH Trial Collaborators. Predicting outcome after traumatic brain injury: practical prognostic models based on large cohort of international patients. BMJ. 2008;336(7641):425-429.
- MDCalc: https://www.mdcalc.com/calc/10014/impact-score-outcomes-head-injury