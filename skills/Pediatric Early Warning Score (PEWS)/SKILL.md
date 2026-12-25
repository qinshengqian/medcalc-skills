---
name: Pediatric Early Warning Score (PEWS)
description: Identifies pediatric patients at risk for clinical deterioration by scoring behavior, cardiovascular, and respiratory parameters.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: behavior_score
    type: integer
    description: Score for behavioral assessment (0-3)
  - name: cardiovascular_score
    type: integer
    description: Score for cardiovascular assessment (0-3)
  - name: respiratory_score
    type: integer
    description: Score for respiratory assessment (0-3)
  - name: nebulizer_score
    type: integer
    description: Score for quarter hourly nebulizers (0-1)
  - name: vomiting_score
    type: integer
    description: Score for persistent vomiting post-surgery (0-1)
  - name: total_pews
    type: integer
    description: Total PEWS score (0-12)
  - name: risk_category
    type: string
    description: Risk category (Low, Medium, High, Critical)
---

# Pediatric Early Warning Score (PEWS)

## Description
The Pediatric Early Warning Score (PEWS) is a validated scoring system used to identify pediatric patients at risk for clinical deterioration. It assesses three primary domains (behavior, cardiovascular, respiratory) plus two supplementary items (quarter hourly nebulizers and post-surgical vomiting) to generate a total score from 0-12.

## Clinical Use Case
PEWS is used for hospitalized pediatric patients to:
- Identify early signs of clinical deterioration
- Guide escalation of care decisions
- Determine frequency of vital signs monitoring
- Trigger rapid response team activation

## Calculation Steps

### 1. Behavior Score (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Playing/appropriate |
| 1 | Sleeping |
| 2 | Irritable |
| 3 | Lethargic/confused or reduced response to pain |

### 2. Cardiovascular Score (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Pink OR capillary refill 1–2 seconds |
| 1 | Pale OR capillary refill 3 seconds |
| 2 | Gray OR capillary refill 4 seconds OR tachycardia of 20 bpm above normal |
| 3 | Gray and mottled OR capillary refill ≥5 seconds OR tachycardia of 30 bpm above normal OR bradycardia |

### 3. Respiratory Score (0-3)
| Score | Criteria |
|-------|----------|
| 0 | Within normal parameters, no retractions |
| 1 | >10 above normal parameters using accessory muscles OR 30+ %FiO2 or 4+ L/min |
| 2 | >20 above normal parameters and retractions OR 40+ %FiO2 or 6+ L/min |
| 3 | Five below normal parameters with retractions and grunting OR 50% FiO2 or 8+ L/min |

### 4. Quarter Hourly Nebulizers (0-1)
| Score | Criteria |
|-------|----------|
| 0 | No |
| 1 | Yes |

### 5. Persistent Vomiting Following Surgery (0-1)
| Score | Criteria |
|-------|----------|
| 0 | No |
| 1 | Yes |

### Total PEWS = Sum of all component scores (0-12)

### Normal Heart Rate Ranges by Age
| Age | Normal HR Range (bpm) |
|-----|----------------------|
| 0-3 months | 100-150 |
| 3-6 months | 90-140 |
| 6-12 months | 80-140 |
| 1-3 years | 80-130 |
| 3-5 years | 80-120 |
| 5-8 years | 70-110 |
| 8-12 years | 60-100 |
| 12+ years | 55-90 |

### Normal Respiratory Rate Ranges by Age
| Age | Normal RR Range (breaths/min) |
|-----|-------------------------------|
| 0-3 months | 30-60 |
| 3-6 months | 30-45 |
| 6-12 months | 25-40 |
| 1-3 years | 20-30 |
| 3-5 years | 20-25 |
| 5-8 years | 18-25 |
| 8-12 years | 18-25 |
| 12+ years | 12-20 |

## Interpretation
| Total PEWS | Risk Category | Action |
|------------|---------------|--------|
| 0-1 | Low | Routine monitoring |
| 2-3 | Medium | Increase monitoring frequency, inform senior staff |
| 4-5 | High | Urgent review by senior clinician, consider ICU consultation |
| ≥6 | Critical | Immediate escalation, activate resuscitation team, ICU admission |

## References
- Monaghan A. Pediatric Early Warning Score (PEWS). MDCalc. https://www.mdcalc.com/calc/3901/pediatric-early-warning-score-pews
- Duncan H, et al. Pediatric Early Warning Systems. Arch Dis Child. 2007;92(4):297-302.

## How to Run
bash
python "Pediatric Early Warning Score (PEWS)/scripts/main.py" --patient_id <PATIENT_ID>
