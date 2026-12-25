---
name: Cumulative Illness Rating Scale-Geriatric (CIRS-G)
description: Assesses multi-system comorbidity burden in older adults across 14 organ systems (plus optional hematologic category) with scores 0-4 each, producing total score, number of categories with morbidity, and severity index.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for diagnostic records and lab results
outputs:
  - name: total_score
    type: integer
    description: Sum of all 14 (or 15 with hematologic) category scores
  - name: num_categories_with_morbidity
    type: integer
    description: Number of categories scored ≥ 1 (indicating at least minor morbidity)
  - name: severity_index
    type: float
    description: Ratio of total score to number of categories with morbidity (mean severity per involved system)
  - name: num_categories_severe
    type: integer
    description: Number of categories scored ≥ 3 (severe or extremely severe)
  - name: category_scores
    type: object
    description: Detailed breakdown of scores per organ system category
---

# Cumulative Illness Rating Scale-Geriatric (CIRS-G)

## Description
The CIRS-G is a validated instrument for assessing the burden of chronic illness in older adults. It rates comorbidities across 14 organ systems (with an optional 15th hematologic category for hematologic malignancies), each on a 0–4 severity scale. It produces a total comorbidity score, the number of affected systems, and a severity index (mean severity across involved systems).

## Clinical Use Case
Used in geriatric and oncologic settings to systematically quantify comorbidity burden, predict treatment tolerance, and guide decisions about aggressive vs. conservative treatment approaches. Particularly useful for older adults being considered for disease-modifying therapies where comorbidity burden may affect tolerance and outcomes.

## Scoring Criteria (per organ system)

| Score | Meaning |
|-------|---------|
| 0 | No problem |
| 1 | Current minor problem; past history with no sequelae and no current limitation |
| 2 | Moderate disability or morbidity; requires first-line therapy or significant medical management |
| 3 | Severe disability or constant significant morbidity; hard to control with therapy |
| 4 | Extremely severe; immediate life-threatening condition |

## 14 Organ System Categories

| # | Category | Examples |
|---|----------|----------|
| 1 | Cardiac | Arrhythmias, heart failure, CAD, valvular disease |
| 2 | Hypertension | Primary or secondary hypertension |
| 3 | Vascular | Peripheral vascular disease, aortic aneurysm, TIA/stroke sequelae |
| 4 | Respiratory | COPD, asthma, bronchitis, pneumonia |
| 5 | Eye, Ear, Nose, Throat (EENT) | Hearing loss, vision impairment, sinus disease |
| 6 | Upper GI | GERD, peptic ulcer, esophagitis |
| 7 | Lower GI | Constipation, IBS, diverticulosis, IBD |
| 8 | Hepatic | Liver disease, cirrhosis, hepatitis |
| 9 | Renal | CKD, elevated creatinine, nephrolithiasis |
| 10 | Genitourinary | Incontinence, BPH, UTI, pelvic floor disorders |
| 11 | Musculoskeletal/Integument | Osteoarthritis, osteoporosis, skin ulcers |
| 12 | Neurological | Dementia, Parkinson's, neuropathy, seizure disorder |
| 13 | Endocrine/Metabolic | Diabetes, thyroid disease, metabolic syndrome |
| 14 | Psychiatric | Depression, anxiety, psychosis, substance use |

## Optional 15th Category
| 15 | Hematologic | Myelodysplastic syndrome, leukemia, lymphoma, anemia of chronic disease |

## Calculation Steps
1. Query diagnostic records from the EHR for the patient
2. Map each diagnosis to the appropriate CIRS-G organ system category
3. Assign severity scores (0–4) based on diagnosis nature, clinical context, and lab values
4. Calculate: Total Score = sum of all category scores
5. Calculate: Number of categories with morbidity = count of categories scored ≥ 1
6. Calculate: Severity Index = Total Score / Number of categories with morbidity
7. Calculate: Number of severe categories = count of categories scored ≥ 3

## Interpretation

| Metric | Typical Range | Interpretation |
|--------|---------------|---------------|
| Total Score | 0–56 (14 categories) or 0–60 (15 categories) | Higher = greater comorbidity burden; >20 suggests high burden in 14-category version |
| Severity Index | 1.0–4.0 | Higher = greater average severity per involved system; >2.0 suggests predominantly moderate-severe conditions |
| Categories with morbidity | 0–14 or 0–15 | Reflects breadth of illness across organ systems |
| Severe categories (≥3) | 0–14 or 0–15 | Any category ≥3 warrants special clinical attention |

## References
- Miller MD, et al. Rating chronic medical illness burden in geriatric practice and research: application of the Cumulative Illness Rating Scale. Psychiatry Res. 1992;41(3):237-248.
- Salvi F, et al. A manual of guidelines to score the modified Cumulative Illness Rating Scale and its validation in acute hospitalized elderly patients. J Am Geriatr Soc. 2008;56(10):1926-1931.

## How to Run
bash
python "Cumulative Illness Rating Scale-Geriatric CIRS-G/scripts/main.py" --patient_id <PATIENT_ID>
