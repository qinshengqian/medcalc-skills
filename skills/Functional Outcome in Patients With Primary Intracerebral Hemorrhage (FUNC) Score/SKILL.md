---
name: Functional Outcome in Patients With Primary Intracerebral Hemorrhage (FUNC) Score
description: Predicts the probability of functional independence at 90 days in patients with primary intracerebral hemorrhage
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: func_score
    type: integer
    description: Total FUNC score (0-8)
  - name: probability_functional_independence
    type: float
    description: Predicted probability of functional independence at 90 days (%)
---

# Functional Outcome in Patients With Primary Intracerebral Hemorrhage (FUNC) Score

## Description
The FUNC score predicts the probability of functional independence (modified Rankin Scale score ≤2) at 90 days after primary intracerebral hemorrhage. It was developed by Rost et al. (Neurology, 2008) and validated in a large cohort.

## Clinical Use Case
Use this score for patients with primary (non-traumatic) intracerebral hemorrhage to provide prognostic information about the likelihood of functional recovery. Helpful for family counseling, goals-of-care discussions, and discharge planning.

## Calculation Steps
The FUNC score uses 5 clinical and imaging variables:

### 1. Age
- <70 years → 0 points
- 70–79 years → 1 point
- ≥80 years → 2 points

### 2. ICH Volume
- <30 mL → 0 points
- 30–60 mL → 1 point
- ≥60 mL → 2 points

### 3. Glasgow Coma Scale (GCS) at ICH presentation
- ≥14 → 0 points
- 9–13 → 1 point
- ≤8 → 2 points

### 4. ICH Location
- Lobar → 0 points
- Deep (basal ganglia, thalamus, brainstem, cerebellum) → 1 point

### 5. Pre-ICH Cognitive Impairment
- No → 0 points
- Yes → 1 point

**Total FUNC Score** = Sum of all component scores (range 0–8)

## Interpretation
| FUNC Score | Probability of Functional Independence at 90 Days |
|------------|--------------------------------------------------|
| 0 | ~0% |
| 1 | ~3% |
| 2 | ~10% |
| 3 | ~26% |
| 4 | ~45% |
| 5 | ~62% |
| 6 | ~76% |
| 7 | ~86% |
| 8 | ~92% |

- Higher scores indicate better prognosis
- A score of 0–2 suggests very low probability of functional independence
- A score of 5–8 suggests moderate-to-high probability of functional independence

## How to Run
bash
python "Functional Outcome in Patients With Primary Intracerebral Hemorrhage (FUNC) Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rost NS, Greenberg SM, Rosand J. The FUNC score for predicting functional independence after intracerebral hemorrhage. Neurology. 2008;71(19):1534-1538.
- Hemphill JC 3rd, et al. Guidelines for the Management of Spontaneous Intracerebral Hemorrhage. Stroke. 2015;46(7):2032-2060.