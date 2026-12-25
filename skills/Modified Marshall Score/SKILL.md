---
name: Modified Marshall Score
description: Assesses organ failure in acute pancreatitis across respiratory, renal, and cardiovascular systems using the Modified Marshall Scoring System (Revised Atlanta Classification 2012).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: respiratory_score
    type: integer
    description: Respiratory organ failure score (0-4) based on PaO2/FiO2 ratio
  - name: renal_score
    type: integer
    description: Renal organ failure score (0-4) based on serum creatinine
  - name: cardiovascular_score
    type: integer
    description: Cardiovascular organ failure score (0-4) based on systolic BP and vasopressor use
  - name: modified_marshall_score
    type: integer
    description: Maximum score across all three organ systems (0-4)
  - name: organ_failure
    type: boolean
    description: Whether organ failure is present (score >= 2 in any system)
  - name: organs_with_failure
    type: integer
    description: Number of organ systems with failure (score >= 2)
---

# Modified Marshall Score

## Description
The Modified Marshall Score is the recommended scoring system for defining organ failure in acute pancreatitis, as specified by the 2012 Revised Atlanta Classification. It evaluates three organ systems — respiratory, renal, and cardiovascular — and assigns a score from 0 to 4 for each. Organ failure is defined as a score of ≥2 in any one organ system. Persistent organ failure (>48 hours) is a key determinant of severe acute pancreatitis.

## Clinical Use Case
This score is used to:
- Determine the severity of acute pancreatitis (mild, moderate, or severe)
- Identify patients with organ failure who require ICU-level care
- Distinguish transient from persistent organ failure
- Guide clinical decision-making regarding monitoring intensity and intervention timing

## Calculation Steps

### 1. Respiratory Score (PaO2/FiO2 ratio)
| Score | PaO2/FiO2 (mmHg) |
|-------|-------------------|
| 0     | > 400             |
| 1     | 301–400           |
| 2     | 201–300           |
| 3     | 101–200           |
| 4     | ≤ 100             |

For non-ventilated patients, estimate FiO2:
- Room air: 21%
- 2 L/min nasal: ~25%
- 4 L/min nasal: ~30%
- 6-8 L/min: ~40%
- 9-10 L/min: ~50%

### 2. Renal Score (serum creatinine, mg/dL)
| Score | Creatinine (mg/dL) |
|-------|---------------------|
| 0     | ≤ 1.0               |
| 1     | 1.1–1.9             |
| 2     | 2.0–3.4             |
| 3     | 3.5–4.9             |
| 4     | ≥ 5.0               |

### 3. Cardiovascular Score
| Score | Systolic BP (mmHg) + Vasopressor Status                    |
|-------|-------------------------------------------------------------|
| 0     | SBP ≥ 90, no vasopressors                                   |
| 1     | SBP < 90, responsive to fluid resuscitation                 |
| 2     | SBP < 90, requires low-dose vasopressor (dopamine ≤5 μg)   |
| 3     | SBP < 90, requires moderate-dose vasopressor (dopamine 6-15 μg or epinephrine ≤0.1 μg) |
| 4     | SBP < 90, requires high-dose vasopressor (dopamine >15 μg or epinephrine >0.1 μg)      |

### 4. Final Score
Modified Marshall Score = max(respiratory_score, renal_score, cardiovascular_score)

## Interpretation
- **Score 0**: No organ dysfunction
- **Score 1**: Organ dysfunction (not yet failure)
- **Score ≥ 2**: Organ failure present — defines **severe acute pancreatitis** if persistent (>48h)
  - Transient organ failure: resolves within 48 hours → moderate acute pancreatitis
  - Persistent organ failure: lasts >48 hours → severe acute pancreatitis
- **Multiple organ failure** (score ≥ 2 in ≥ 2 systems): highest mortality risk

## Data Sources (EHR)
- **Admission Time**: admission_record table, used to filter labs/vitals to the first 24h of admission
- **PaO2**: laboratory_result table, test_item_name = 'PaO2'
- **FiO2**: Derived from ABG comment field (e.g., '2 L/min nasal cannula' → 0.25, 'Room air' → 0.21)
- **Creatinine**: laboratory_result table, test_item_name = 'Creatinine'
- **Systolic BP**: vital_signs table, systolic_pressure field
- **Vasopressor use**: Derived from order_inpatient or clinical context

## References
- Marshall JC, Cook DJ, Christou NV, et al. Multiple organ dysfunction score: a reliable descriptor of a complex clinical outcome. Crit Care Med 1995;23(10):1638-52.
- Banks PA, Bollen TL, Dervenis C, et al. Classification of acute pancreatitis—2012: revision of the Atlanta classification and definitions by international consensus. Gut 2013;62(1):102-111.

## How to Run
bash
python Modified Marshall Score/scripts/main.py --patient_id <PATIENT_ID>

