---
name: HACOR Score for NIV Failure
description: Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients, assessed 1 hour after NIV initiation.
inputs:
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: ph
    type: float
    description: Arterial pH value
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score (15 = normal consciousness)
  - name: pao2_fio2
    type: float
    description: PaO2/FiO2 ratio in mm Hg (Horowitz Index)
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
outputs:
  - name: hacor_score
    type: integer
    description: Total HACOR score (0-25), where >5 indicates high risk of NIV failure
  - name: risk_category
    type: string
    description: Risk category - 'Low risk' (score ≤5) or 'High risk' (score >5)
---

# HACOR Score for NIV Failure

## Description
The HACOR Score is a validated clinical tool that predicts the likelihood of noninvasive ventilation (NIV) failure in hypoxemic patients. It should be applied **1 hour after initiating NIV**. The acronym HACOR stands for the five components: **H**eart rate, **A**cidosis (pH), **C**onsciousness (GCS), **O**xygenation (PaO₂/FiO₂), and **R**espiratory rate.

## Clinical Use Case
Use this score for patients with hypoxemic respiratory failure who have been placed on noninvasive ventilation (e.g., BiPAP/CPAP). A score >5 at 1 hour of NIV corresponds to a >80% risk of NIV failure, and early intubation should be considered. A score ≤5 suggests the patient is likely to tolerate NIV, but close monitoring should continue.

## Calculation Steps
The HACOR Score is calculated as the sum of points from five components:

### H - Heart rate (beats/min)
| Range | Points |
|-------|--------|
| ≤120 | 0 |
| ≥121 | 1 |

### A - Acidosis (pH)
| Range | Points |
|-------|--------|
| ≥7.35 | 0 |
| 7.30–7.34 | 2 |
| 7.25–7.29 | 3 |
| <7.25 | 4 |

### C - Consciousness (GCS)
| Range | Points |
|-------|--------|
| 15 | 0 |
| 13–14 | 2 |
| 11–12 | 5 |
| ≤10 | 10 |

### O - Oxygenation (PaO₂/FiO₂, mm Hg)
| Range | Points |
|-------|--------|
| ≥201 | 0 |
| 176–200 | 2 |
| 151–175 | 3 |
| 126–150 | 4 |
| 101–125 | 5 |
| ≤100 | 6 |

### R - Respiratory rate (breaths/min)
| Range | Points |
|-------|--------|
| ≤30 | 0 |
| 31–35 | 1 |
| 36–40 | 2 |
| 41–45 | 3 |
| ≥46 | 4 |

## Interpretation
- **Score ≤5**: Low risk of NIV failure. Continue NIV with close monitoring.
- **Score >5**: High risk of NIV failure (>80% probability). Early intubation should be considered to reduce in-hospital mortality.

## How to Run
bash
python "HACOR Score for NIV Failure/scripts/main.py" --patient_id <PATIENT_ID>

Optional clinical override arguments (use when database values are missing or clinical context differs):
  --heart_rate <int>      Override heart rate (bpm)
  --ph <float>            Override arterial pH
  --gcs <int>             Override GCS score
  --pao2 <float>          Override PaO2 (mm Hg)
  --fio2 <float>          Override FiO2 as fraction (e.g. 0.60 for 60%)
  --respiratory_rate <int> Override respiratory rate (breaths/min)


## References
1. Duan J, et al. A new score for predicting failure of non-invasive ventilation in patients with acute hypoxaemic respiratory failure. Crit Care. 2017;21(1):68.
2. Duan J, et al. An updated HACOR score for predicting the failure of noninvasive ventilation in ICU patients. Crit Care. 2022;26:143.
3. Nair A, et al. HACOR score to predict failure of non-invasive ventilation: A systematic review and meta-analysis. J Crit Care. 2022;72:154-161.