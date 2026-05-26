---
name: El-Ganzouri Risk Index (EGRI) for Difficult Airway
description: Predicts risk of difficult airway using seven clinical predictors to calculate a composite score (0-12)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: egri_score
    type: integer
    description: El-Ganzouri Risk Index total score (0-12)
  - name: risk_category
    type: string
    description: Risk stratification (low, intermediate, or high risk of difficult airway)
---

# El-Ganzouri Risk Index (EGRI) for Difficult Airway

## Description
The El-Ganzouri Risk Index (EGRI), also known as the Simplified Airway Risk Index (SARI), is a multivariate risk score that estimates the probability of difficult tracheal intubation. It integrates seven independent predictors of difficult airway into a single numerical score ranging from 0 to 12.

## Clinical Use Case
Use this calculator when evaluating a patient who requires endotracheal intubation, particularly in settings where difficult airway risk assessment is critical (e.g., pre-anesthesia evaluation, ICU intubation, emergency airway management). It is especially useful for patients with multiple anatomic risk factors for difficult intubation.

## Calculation Steps
The EGRI score is calculated by summing points from seven predictors:

### 1. Mouth Opening (Inter-incisor Distance)
| Finding | Points |
|---------|--------|
| ≥4 cm | 0 |
| <4 cm | +1 |

### 2. Thyromental Distance
| Finding | Points |
|---------|--------|
| >6.5 cm | 0 |
| 6.0–6.5 cm | +1 |
| <6.0 cm | +2 |

### 3. Modified Mallampati Classification
| Finding | Points |
|---------|--------|
| Class I (soft palate, fauces, uvula, pillars seen) | 0 |
| Class II (soft palate, fauces, uvula seen) | +1 |
| Class III (soft palate and base of uvula seen) | +2 |
| Class IV (soft palate not visible) | +2 |

### 4. Neck Movement (Flexion + Extension)
| Finding | Points |
|---------|--------|
| >90° | 0 |
| 80–90° | +1 |
| <80° | +2 |

### 5. Ability to Prognath (Advance Lower Jaw Forward)
| Finding | Points |
|---------|--------|
| Yes | 0 |
| No | +1 |

### 6. Weight
| Finding | Points |
|---------|--------|
| <90 kg | 0 |
| 90–110 kg | +1 |
| >110 kg | +2 |

### 7. History of Difficult Intubation
| Finding | Points |
|---------|--------|
| None | 0 |
| Questionable | +1 |
| Definite | +2 |

**Total EGRI Score = Sum of all seven component scores (range: 0–12)**

## Interpretation
| EGRI Score | Risk Category | Clinical Implication |
|------------|---------------|---------------------|
| 0–3 | Low risk | Standard airway management approach |
| 4–7 | Intermediate risk | Enhanced preparation; consider video-assisted laryngoscopy |
| 8–12 | High risk | Significant difficult airway risk; consider awake intubation, advanced airway techniques, and calling for expert help |

A score of ≥7 is highly predictive of difficult laryngoscopy and intubation.

## References
1. El-Ganzouri AR, McCarthy RJ, Tuman KJ, Tanck EN, Ivankovich AD. Preoperative airway assessment: predictive value of a multivariate risk index. Anesth Analg. 1996;82(6):1197-1204.
2. Cortellazzi P, Minati L, Falcone C, et al. Predictive value of the El-Ganzouri multivariate risk index for difficult tracheal intubation: a comparison of Glidescope® videolaryngoscopy and conventional Macintosh laryngoscopy. Br J Anaesth. 2007;99(6):906-911.
3. MDCalc. El-Ganzouri Risk Index (EGRI) for Difficult Airway. https://www.mdcalc.com/calc/10149/el-ganzouri-risk-index-egri-difficult-airway

## How to Run
bash
python "El-Ganzouri Risk Index (EGRI) for Difficult Airway/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's airway assessment data from examination_report and anethesia_record tables
2. Extract the seven EGRI predictors from the clinical documentation
3. Calculate the EGRI score using the validated point system
4. Output the total score, individual component breakdown, and risk category