---
name: Mayo Score/Disease Activity Index (DAI) for Ulcerative Colitis
description: Calculates the Mayo Score (DAI) for UC based on stool frequency, rectal bleeding, endoscopic findings, and physician global assessment. Total score ranges from 0-12.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: stool_frequency_score
    type: integer
    description: Stool frequency subscore (0-3)
  - name: rectal_bleeding_score
    type: integer
    description: Rectal bleeding subscore (0-3)
  - name: endoscopic_score
    type: integer
    description: Endoscopic findings subscore (0-3)
  - name: physician_global_score
    type: integer
    description: Physician's global assessment subscore (0-3)
  - name: total_mayo_score
    type: integer
    description: Total Mayo Score (0-12)
  - name: disease_activity
    type: string
    description: Disease activity category (Remission/Mild/Moderate/Severe)
---

# Mayo Score/Disease Activity Index (DAI) for Ulcerative Colitis

## Description
The Mayo Score (also known as the Disease Activity Index or DAI) is a composite scoring system used to assess disease activity in ulcerative colitis. It incorporates four subscales: stool frequency, rectal bleeding, endoscopic findings, and physician's global assessment.

## Clinical Use Case
Used to objectively quantify disease severity in ulcerative colitis at baseline and track response to treatment over time. Essential for clinical trials and routine management of UC patients.

## Calculation Steps

### 1. Stool Frequency (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Normal number of stools for this patient |
| 1 | 1-2 stools/day more than normal |
| 2 | 3-4 stools/day more than normal |
| 3 | ≥5 stools/day more than normal |

### 2. Rectal Bleeding (0-3)
| Score | Criteria |
|-------|----------|
| 0 | No blood seen |
| 1 | Streaks of blood with stool less than half the time |
| 2 | Obvious blood with stool most of the time |
| 3 | Blood alone without stool |

### 3. Endoscopic Findings (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Normal or inactive disease |
| 1 | Mild disease (erythema, decreased vascular pattern, mild friability) |
| 2 | Moderate disease (marked erythema, absent vascular pattern, friability, erosions) |
| 3 | Severe disease (spontaneous bleeding, ulceration) |

### 4. Physician's Global Assessment (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Normal |
| 1 | Mild |
| 2 | Moderate |
| 3 | Severe |

### Total Score & Interpretation
- Sum of all 4 subscores (range 0-12)
- **Remission**: Score 0-1
- **Mild**: Score 2-5
- **Moderate**: Score 6-10
- **Severe**: Score 11-12

## Interpretation
The total Mayo Score provides a standardized measure of UC disease activity. Serial measurements allow objective tracking of treatment response. A decrease of ≥3 points is generally considered a clinically meaningful response.

## References
- Schroeder KW, Tremaine WJ, Ilstrup DM. Coated oral 5-aminosalicylic acid therapy for mildly to moderately active ulcerative colitis. N Engl J Med. 1987;317(26):1625-1629.
- Lewis JD, Chuai S, Nessel L, et al. Use of the noninvasive components of the Mayo score to assess clinical response in ulcerative colitis. Inflamm Bowel Dis. 2008;14(12):1660-1666.

## How to Run
bash
python "Mayo Score Disease Activity Index for Ulcerative Colitis/scripts/main.py" --patient_id <PATIENT_ID>
