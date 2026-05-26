---
name: Modified Sequential Organ Failure Assessment (mSOFA) Score
description: Predicts ICU mortality using mostly clinical variables and fewer labs (similar to SOFA). Uses SpO2/FiO2 ratio instead of PaO2/FiO2, and jaundice instead of bilirubin for liver, reducing lab dependency.
inputs:
  - name: spo2
    type: float
    description: Peripheral oxygen saturation (%). If not available, can be estimated from PaO2.
  - name: fio2
    type: float
    description: Fraction of inspired oxygen (0.21-1.0). Estimated from oxygen delivery device.
  - name: jaundice
    type: boolean
    description: Presence of scleral icterus or jaundice on clinical examination.
  - name: map
    type: float
    description: Mean arterial pressure in mmHg. Calculated as (SBP + 2*DBP)/3.
  - name: vasopressors
    type: string
    description: Vasopressor use and dosage. Options: None, dopamine_leq5, dopamine_gt5, dopamine_gt15, dobutamine_any, epinephrine_leq01, epinephrine_gt01, norepinephrine_leq01, norepinephrine_gt01
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score (3-15). Best/highest GCS in 24-hour period recommended.
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL.
outputs:
  - name: msofa_score
    type: integer
    description: Total mSOFA score (0-19), higher scores indicate worse organ dysfunction.
  - name: respiratory_score
    type: integer
    description: Respiratory component score (0-4) based on SpO2/FiO2 ratio.
  - name: liver_score
    type: integer
    description: Liver component score (0 or 3) based on jaundice presence.
  - name: cardiovascular_score
    type: integer
    description: Cardiovascular component score (0-4) based on MAP and vasopressors.
  - name: cns_score
    type: integer
    description: CNS component score (0-4) based on GCS.
  - name: renal_score
    type: integer
    description: Predicts ICU mortality using mostly clinical variables and fewer labs (similar to SOFA). Uses SpO2/FiO2 ratio instead of PaO2/FiO2, and jaundice instead of bilirubin for liver, reducing lab dependency.
---

# Modified Sequential Organ Failure Assessment (mSOFA) Score

## Description
The mSOFA Score is a modified version of the original SOFA score that predicts ICU mortality using mostly clinical variables and fewer laboratory measurements. It was developed to be easier to implement in resource-constrained settings. Key modifications from the original SOFA include:
- **Respiratory**: Uses SpO2/FiO2 ratio instead of PaO2/FiO2 (eliminating need for ABG)
- **Liver**: Uses presence of scleral icterus/jaundice instead of serum bilirubin level
- **Coagulation**: Omitted (original SOFA used platelet count)
- **Cardiovascular, CNS, Renal**: Same as original SOFA

## Clinical Use Case
- Assessing severity of organ dysfunction in critically ill patients
- Sepsis assessment and prognostication
- Triage decisions in resource-limited settings
- Serial monitoring of organ dysfunction over time
- COVID-19 critical care assessment

## Calculation Steps

### 1. Respiratory (SpO2/FiO2 ratio)
| SpO2/FiO2 | Score |
|-----------|-------|
| >400 | 0 |
| >315 to ≤400 | 1 |
| >235 to ≤315 | 2 |
| >150 to ≤235 | 3 |
| ≤150 | 4 |

**FiO2 Estimation from oxygen delivery:**
- Room air: 0.21
- Nasal cannula: 0.24 + 0.04 per L/min (e.g., 4L/min ≈ 0.36-0.40)
- Simple mask: 0.40-0.60
- Venturi mask: as specified by device
- Non-rebreather: 0.60-0.90

### 2. Liver (Clinical jaundice)
| Finding | Score |
|---------|-------|
| No scleral icterus/jaundice | 0 |
| Scleral icterus or jaundice present | 3 |

### 3. Cardiovascular (Hypotension)
| Finding | Score |
|---------|-------|
| No hypotension | 0 |
| MAP <70 mmHg | 1 |
| Dopamine ≤5 mcg/kg/min or dobutamine (any dose) | 2 |
| Dopamine >5 mcg/kg/min, epinephrine ≤0.1 mcg/kg/min, or norepinephrine ≤0.1 mcg/kg/min | 3 |
| Dopamine >15 mcg/kg/min, epinephrine >0.1 mcg/kg/min, or norepinephrine >0.1 mcg/kg/min | 4 |

### 4. CNS (Glasgow Coma Scale)
| GCS | Score |
|-----|-------|
| 15 | 0 |
| 13-14 | 1 |
| 10-12 | 2 |
| 6-9 | 3 |
| <6 | 4 |

### 5. Renal (Creatinine)
| Creatinine (mg/dL) | Score |
|--------------------|-------|
| <1.2 | 0 |
| 1.2-1.9 | 1 |
| 2.0-3.4 | 2 |
| 3.5-4.9 | 3 |
| >5.0 | 4 |

### Total Score
Sum of all component scores (range 0-19).

## Interpretation
- **Score 0**: Normal organ function; very low mortality risk
- **Score 1-5**: Mild organ dysfunction; low mortality risk
- **Score 6-9**: Moderate organ dysfunction; significant mortality risk
- **Score 10-14**: Severe organ dysfunction; high mortality risk
- **Score ≥15**: Very severe organ dysfunction; very high mortality risk

In the context of sepsis:
- SOFA score increase ≥2 from baseline = organ dysfunction consistent with sepsis
- mSOFA can be used as a practical alternative when labs are limited

## References
1. Grissom CK, et al. A Modified Sequential Organ Failure Assessment (mSOFA) Score Predicts ICU Mortality. Crit Care Med. 2010;38:5.
2. MDCalc: Modified Sequential Organ Failure Assessment (mSOFA) Score. https://www.mdcalc.com/calc/10287/
3. Vincent JL, et al. Use of the SOFA score to assess the incidence of organ dysfunction/failure in intensive care units. Crit Care Med. 1998;26:1793-1800.

## How to Run
bash
python "Modified Sequential Organ Failure Assessment (mSOFA) Score/scripts/main.py" --patient_id <PATIENT_ID>
