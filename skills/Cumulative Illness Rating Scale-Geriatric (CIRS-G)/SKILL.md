---
name: Cumulative Illness Rating Scale-Geriatric (CIRS-G)
description: Quantifies burden of disease in elderly patients across 14 organ systems, each rated 0-4 for severity
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Sum of all 14 organ system scores (range 0-56)
  - name: number_of_affected_systems
    type: integer
    description: Count of organ systems with score > 0 (range 0-14)
  - name: maximum_score
    type: integer
    description: Highest score among any single organ system (range 0-4)
  - name: severity_index
    type: float
    description: Total score divided by number of affected systems
---

# Cumulative Illness Rating Scale-Geriatric (CIRS-G)

## Description
The CIRS-G measures the medical and psychiatric illness burden in older adults by rating the severity of comorbidities across 14 organ systems. Each system is scored from 0 (no problem) to 4 (extremely severe/immediate treatment required/end organ failure).

## Clinical Use Case
Used to systematically quantify comorbidity burden in geriatric patients, especially when considering treatment tolerance for intensive therapies (e.g., chemotherapy, disease-modifying treatments for MDS). A higher CIRS-G score indicates greater illness burden and may warrant a more cautious treatment approach or comprehensive geriatric assessment.

## The 14 Organ Systems
1. Heart
2. Vascular
3. Hematopoietic
4. Respiratory
5. Eyes, Ears, Nose, Throat, and Larynx
6. Upper GI
7. Lower GI
8. Liver, Pancreas, and Biliary
9. Renal
10. Genitourinary
11. Musculoskeletal and Skin
12. Neurologic
13. Endocrine and Breast
14. Psychiatric Illness

## Scoring Criteria (per system)
- **0**: No problem affecting that system
- **1**: Current mild problem or past significant problem
- **2**: Moderate disability or morbidity, requires first-line therapy
- **3**: Severe disability or morbidity, requires second-line or intensive therapy
- **4**: Extremely severe, immediate treatment required, end organ failure

## Key Outputs
- **Total Score**: Sum of all 14 system scores (0-56); higher = greater comorbidity burden
- **Number of Affected Systems**: Count of systems with score > 0 (0-14)
- **Maximum Score**: Highest individual system score (0-4)
- **Severity Index**: Total score / Number of affected systems; measures average illness severity

## Interpretation
- Total score >10 indicates significant comorbidity burden
- Maximum score ≥3 indicates at least one severely affected organ system
- Severity index helps distinguish between many mild conditions vs fewer severe conditions
- In oncology/hematology, higher CIRS-G scores correlate with reduced treatment tolerance and worse outcomes

## How to Run
bash
python "Cumulative Illness Rating Scale-Geriatric (CIRS-G)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Miller MD, Paradis CF, et al. Rating chronic medical illness burden in geropsychiatric practice and research: application of the Cumulative Illness Rating Scale. Psychiatry Res. 1992;41(3):237-248.
- Salvi F, et al. A manual of guidelines to improve the validity of the cumulative illness rating scale. J Clin Epidemiol. 2008;61(7):714-720.
- MDCalc CIRS-G: https://www.mdcalc.com/calc/10088/cumulative-illness-rating-scale-geriatric-cirs-g