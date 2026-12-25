---
name: SOFA Score
description: Sequential Organ Failure Assessment score to quantify organ dysfunction across 6 organ systems (respiration, coagulation, liver, cardiovascular, CNS, renal) in critically ill patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: sofa_score
    type: integer
    description: Total SOFA score (0-24, higher = worse organ dysfunction)
  - name: respiration_score
    type: integer
    description: SOFA respiration subscore (0-4) based on PaO2/FiO2 ratio
  - name: coagulation_score
    type: integer
    description: SOFA coagulation subscore (0-4) based on platelet count
  - name: liver_score
    type: integer
    description: SOFA liver subscore (0-4) based on bilirubin
  - name: cardiovascular_score
    type: integer
    description: SOFA cardiovascular subscore (0-4) based on MAP and vasopressors
  - name: cns_score
    type: integer
    description: SOFA CNS subscore (0-4) based on GCS
  - name: renal_score
    type: integer
    description: SOFA renal subscore (0-4) based on creatinine or urine output
---

# SOFA Score

## Description
The Sequential Organ Failure Assessment (SOFA) score is a mortality prediction score based on the degree of dysfunction of six organ systems. It was originally developed for patients with sepsis but is now widely used in all ICU patients to quantify organ dysfunction and track changes over time.

## Clinical Use Case
- Assessing the degree of organ dysfunction in critically ill patients
- Identifying patients with sepsis (SOFA score increase ≥ 2 points suggests organ dysfunction)
- Tracking organ dysfunction over time in the ICU
- Stratifying patients by severity of illness
- Prognosticating ICU and hospital mortality

## Calculation Steps

### 1. Respiration (PaO2/FiO2 ratio)
| Score | PaO2/FiO2 (mmHg) |
|-------|-------------------|
| 0 | ≥ 400 |
| 1 | < 400 |
| 2 | < 300 |
| 3 | < 200 with respiratory support |
| 4 | < 100 with respiratory support |

### 2. Coagulation (Platelets, ×10³/µL)
| Score | Platelet Count |
|-------|---------------|
| 0 | ≥ 150 |
| 1 | < 150 |
| 2 | < 100 |
| 3 | < 50 |
| 4 | < 20 |

### 3. Liver (Bilirubin)
| Score | Bilirubin (mg/dL) | Bilirubin (µmol/L) |
|-------|-------------------|--------------------|
| 0 | < 1.2 | < 20 |
| 1 | 1.2–1.9 | 20–32 |
| 2 | 2.0–5.9 | 33–101 |
| 3 | 6.0–11.9 | 102–204 |
| 4 | ≥ 12.0 | ≥ 205 |

### 4. Cardiovascular (MAP and Vasopressors)
| Score | Criteria |
|-------|----------|
| 0 | MAP ≥ 70 mmHg |
| 1 | MAP < 70 mmHg |
| 2 | Dopamine ≤ 5 or dobutamine (any dose) |
| 3 | Dopamine > 5 OR epinephrine ≤ 0.1 OR norepinephrine ≤ 0.1 |
| 4 | Dopamine > 15 OR epinephrine > 0.1 OR norepinephrine > 0.1 |

*All vasopressor doses in mcg/kg/min, for at least 1 hour*

### 5. CNS (Glasgow Coma Scale)
| Score | GCS |
|-------|-----|
| 0 | 15 |
| 1 | 13–14 |
| 2 | 10–12 |
| 3 | 6–9 |
| 4 | < 6 |

### 6. Renal (Creatinine or Urine Output)
| Score | Creatinine (mg/dL) | Creatinine (µmol/L) | Urine Output |
|-------|--------------------|---------------------|-------------|
| 0 | < 1.2 | < 110 | - |
| 1 | 1.2–1.9 | 110–170 | - |
| 2 | 2.0–3.4 | 171–299 | - |
| 3 | 3.5–4.9 | 300–440 | < 500 mL/day |
| 4 | ≥ 5.0 | ≥ 441 | < 200 mL/day |

**Total SOFA Score = Sum of all 6 subscores (range 0–24)**

## Interpretation
- SOFA 0–6: Low organ dysfunction, ICU mortality ~10%
- SOFA 7–12: Moderate organ dysfunction, ICU mortality ~15–30%
- SOFA 13–19: Severe organ dysfunction, ICU mortality ~50–80%
- SOFA 20–24: Very severe organ dysfunction, ICU mortality >80%
- An increase of ≥ 2 points from baseline suggests sepsis-related organ dysfunction

## How to Run
bash
python "SOFA Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Vincent JL, et al. Use of the SOFA score to assess the incidence of organ dysfunction/failure in intensive care units. Crit Care Med. 1998;26(11):1793-1800.
- Singer M, et al. The Third International Consensus Definitions for Sepsis and Septic Shock (Sepsis-3). JAMA. 2016;315(8):801-810.