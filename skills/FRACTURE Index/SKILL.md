---
name: FRACTURE Index
description: Predicts fracture risk in postmenopausal women using clinical factors with optional BMD T-score.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR database.
outputs:
  - name: fracture_index_score
    type: integer
    description: The total FRACTURE Index score (range 0-12 with BMD, 0-7 without BMD).
  - name: risk_category
    type: string
    description: Risk stratification based on the score (low vs. high risk for further evaluation).
  - name: score_breakdown
    type: string
    description: Detailed breakdown of points assigned for each clinical factor.
---

# FRACTURE Index

## Description
The FRACTURE Index is a validated clinical prediction tool that estimates fracture risk in postmenopausal women. Developed by Dr. Dennis M. Black and colleagues, it uses readily available clinical risk factors and optionally incorporates bone mineral density (BMD) results to stratify women by their risk of sustaining a fracture over the next 5 years.

## Clinical Use Case
- Used in postmenopausal women to assess fracture risk based on clinical factors alone or with BMD.
- Not recommended for use in men or patients with secondary causes of osteoporosis.
- Helps guide decisions about further evaluation and potential management for osteoporosis.

## Calculation Steps
The FRACTURE Index assigns points based on the following clinical factors:

1. **Age (years)**:
   - <65: 0 points
   - 65-69: +1 point
   - 70-74: +2 points
   - 75-79: +3 points
   - 80-84: +4 points
   - ≥85: +5 points

2. **History of any fracture after age 50**:
   - No/don't know: 0 points
   - Yes: +1 point

3. **Mother's history of hip fracture after age 50**:
   - No/don't know: 0 points
   - Yes: +1 point

4. **Weight**:
   - >125 lb (>56.7 kg): 0 points
   - ≤125 lb (≤56.7 kg): +1 point

5. **Current smoker**:
   - No: 0 points
   - Yes: +1 point

6. **Need to use arms to assist standing from a chair**:
   - No/don't know: 0 points
   - Yes: +2 points

7. **BMD results: total hip T-score** (optional):
   - ≥-1: 0 points
   - Between -1 and -2: +2 points
   - Between -2 and -2.5: +3 points
   - <-2.5: +5 points

## Interpretation
- **Without BMD**: A score of 4 or higher prompts further evaluation and potential management.
- **With BMD**: A score of 6 or higher prompts further evaluation and potential management.

## References
- Black DM, et al. Development and validation of a simple tool to predict fracture risk in postmenopausal women. J Bone Miner Res. 2001;16(11):2056-2064.
- MDCalc: https://www.mdcalc.com/calc/10540/fracture-index

## How to Run
To calculate the FRACTURE Index for a specific patient, run the following command:

bash
python "FRACTURE Index/scripts/main.py" --patient_id <PATIENT_ID>


Replace `<PATIENT_ID>` with the actual patient identifier (e.g., `P000670_44be348b`).

The script will:
1. Query the EHR database for the patient's clinical data (age, weight, fracture history, family history, smoking status, functional status, and BMD if available).
2. Apply the FRACTURE Index scoring rules.
3. Output the total score, score breakdown, and risk category interpretation.