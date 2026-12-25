---
name: HACOR Score for NIV Failure Prediction
description: Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients by assessing heart rate, acidosis, consciousness, oxygenation, and respiratory rate.
inputs:
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: ph
    type: float
    description: Arterial pH value
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score (15 = fully alert)
  - name: pao2
    type: float
    description: Arterial partial pressure of oxygen in mmHg
  - name: fio2
    type: float
    description: Fraction of inspired oxygen (e.g., 0.80 for 80%)
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
outputs:
  - name: hacor_score
    type: integer
    description: Total HACOR score (0-25)
  - name: pao2_fio2_ratio
    type: float
    description: PaO2/FiO2 ratio in mmHg
  - name: risk_category
    type: string
    description: Risk of NIV failure (Low risk ≤5, High risk >5)
---

# HACOR Score for NIV Failure Prediction

## Description
The HACOR Score predicts failure of noninvasive ventilation (NIV) in hypoxemic patients. It should be applied 60 minutes after initiating NIV. The acronym stands for the five components: **H**eart rate, **A**cidosis (pH), **C**onsciousness (GCS), **O**xygenation (PaO₂/FiO₂), and **R**espiratory rate.

## Clinical Use Case
This calculator is used in the ICU or step-down setting for patients with acute hypoxemic respiratory failure who have been placed on noninvasive ventilation (e.g., CPAP, BiPAP). It helps clinicians decide whether to continue NIV or escalate to endotracheal intubation. A score >5 at 1 hour of NIV indicates a >80% risk of NIV failure, and early intubation should be strongly considered.

## Calculation Steps

### H - Heart rate (beats/min)
| Range | Points |
|-------|--------|
| ≤120  | 0      |
| ≥121  | +1     |

### A - Acidosis (pH)
| Range    | Points |
|----------|--------|
| ≥7.35    | 0      |
| 7.30–7.34| +2     |
| 7.25–7.29| +3     |
| <7.25    | +4     |

### C - Consciousness (GCS)
| Range | Points |
|-------|--------|
| 15    | 0      |
| 13–14 | +2     |
| 11–12 | +5     |
| ≤10   | +10    |

### O - Oxygenation (PaO₂/FiO₂, mmHg)
| Range     | Points |
|-----------|--------|
| ≥201      | 0      |
| 176–200   | +2     |
| 151–175   | +3     |
| 126–150   | +4     |
| 101–125   | +5     |
| ≤100      | +6     |

### R - Respiratory rate (breaths/min)
| Range | Points |
|-------|--------|
| ≤30   | 0      |
| 31–35 | +1     |
| 36–40 | +2     |
| 41–45 | +3     |
| ≥46   | +4     |

## Interpretation
- **Score ≤5**: Low risk of NIV failure. Continue NIV with close monitoring.
- **Score >5**: High risk of NIV failure (>80% risk). Early intubation should be strongly considered to reduce in-hospital mortality.

## How to Run
bash
python HACOR\ Score\ for\ NIV\ Failure\ Prediction/scripts/main.py --patient_id <PATIENT_ID>


## References
- Duan J, Han X, Huang S, et al. Does the HACOR Score Predict Failure of Noninvasive Ventilation in Patients With Acute Hypoxemic Respiratory Failure? A Systematic Review and Meta-Analysis. *Chest*. 2022;161(5):1200-1213.
- Duan J, Tang X, Huang S, et al. Assessment of the HACOR Score for Predicting the Failure of Noninvasive Ventilation in Patients With Acute Hypoxemic Respiratory Failure. *Crit Care Med*. 2022;50(8):1224-1233.
- MDCalc: https://www.mdcalc.com/calc/10460/hacor-score