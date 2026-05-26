---
name: Sequential Organ Failure Assessment (SOFA) Score
description: Quantifies organ dysfunction across 6 organ systems (respiration, coagulation, liver, cardiovascular, CNS, renal) for ICU patients, predicting mortality.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: sofa_score
    type: integer
    description: Total SOFA score (0-24), higher indicating more severe organ dysfunction
  - name: respiration_score
    type: integer
    description: SOFA sub-score for respiration (0-4) based on PaO2/FiO2 ratio
  - name: coagulation_score
    type: integer
    description: SOFA sub-score for coagulation (0-4) based on platelet count
  - name: liver_score
    type: integer
    description: SOFA sub-score for liver (0-4) based on bilirubin
  - name: cardiovascular_score
    type: integer
    description: SOFA sub-score for cardiovascular (0-4) based on MAP and vasopressors
  - name: cns_score
    type: integer
    description: SOFA sub-score for CNS (0-4) based on Glasgow Coma Scale
  - name: renal_score
    type: integer
    description: Quantifies organ dysfunction across 6 organ systems (respiration, coagulation, liver, cardiovascular, CNS, renal) for ICU patients, predicting mortality. Extracts data from lab results, vital signs, orders, and clinical text.
---

# Sequential Organ Failure Assessment (SOFA) Score

## Description
The SOFA score is a mortality prediction score based on the degree of dysfunction of six organ systems. It was originally developed to describe organ dysfunction in sepsis but is now widely used in all ICU patients to quantify and track organ dysfunction over time.

## Clinical Use Case
- Assessing severity of organ dysfunction in critically ill ICU patients
- Tracking changes in organ function over time during ICU stay
- Predicting ICU mortality
- Identifying sepsis and septic shock (Sepsis-3 definition: SOFA score increase >= 2 points)

## Data Sources
The calculator retrieves data from the following EHR database tables:
- **laboratory_result**: PaO2, FiO2, platelet count, total bilirubin, creatinine, lactate
- **vital_signs**: Urine output, blood pressure (for MAP calculation)
- **admission_record**: GCS (extracted from physical examination text), MAP, FiO2, vasopressor doses, respiratory support status
- **order_inpatient**: Vasopressor medications (norepinephrine, epinephrine, dopamine, dobutamine, etc.) and respiratory support orders (ventilator, HFNC, NIV, CPAP, BiPAP, etc.)

## Calculation Steps

### 1. Respiration (PaO2/FiO2, mmHg)
| Score | Criteria |
|-------|----------|
| 0 | PaO2/FiO2 >= 400 |
| 1 | PaO2/FiO2 < 400 |
| 2 | PaO2/FiO2 < 300 |
| 3 | PaO2/FiO2 < 200 with respiratory support |
| 4 | PaO2/FiO2 < 100 with respiratory support |

**Respiratory support** includes mechanical ventilation, HFNC (high-flow nasal cannula), NIV (non-invasive ventilation), CPAP, BiPAP, and other supplemental oxygen delivery devices.

### 2. Coagulation (Platelets, x10^3/uL)
| Score | Criteria |
|-------|----------|
| 0 | Platelets >= 150 |
| 1 | Platelets < 150 |
| 2 | Platelets < 100 |
| 3 | Platelets < 50 |
| 4 | Platelets < 20 |

### 3. Liver (Bilirubin, mg/dL)
| Score | Criteria |
|-------|----------|
| 0 | Bilirubin < 1.2 |
| 1 | Bilirubin 1.2-1.9 |
| 2 | Bilirubin 2.0-5.9 |
| 3 | Bilirubin 6.0-11.9 |
| 4 | Bilirubin >= 12.0 |

### 4. Cardiovascular
| Score | Criteria |
|-------|----------|
| 0 | MAP >= 70 mmHg |
| 1 | MAP < 70 mmHg |
| 2 | Dopamine <=5 mcg/kg/min or dobutamine any dose |
| 3 | Dopamine >5 mcg/kg/min or epinephrine <=0.1 mcg/kg/min or norepinephrine <=0.1 mcg/kg/min |
| 4 | Dopamine >15 mcg/kg/min or epinephrine >0.1 mcg/kg/min or norepinephrine >0.1 mcg/kg/min |

### 5. CNS (Glasgow Coma Scale)
| Score | Criteria |
|-------|----------|
| 0 | GCS 15 |
| 1 | GCS 13-14 |
| 2 | GCS 10-12 |
| 3 | GCS 6-9 |
| 4 | GCS < 6 |

### 6. Renal (Creatinine, mg/dL, or Urine Output)
| Score | Criteria |
|-------|----------|
| 0 | Creatinine < 1.2 |
| 1 | Creatinine 1.2-1.9 |
| 2 | Creatinine 2.0-3.4 |
| 3 | Creatinine 3.5-4.9 or urine output < 500 mL/day |
| 4 | Creatinine >= 5.0 or urine output < 200 mL/day |

**Total SOFA Score = Sum of all 6 organ subscores (range 0-24)**

**For the renal component, the worst score from creatinine OR urine output criteria is used.**

## Interpretation
- SOFA 0-6: Low organ dysfunction; ICU mortality ~10%
- SOFA 7-9: Moderate organ dysfunction; ICU mortality ~15-20%
- SOFA 10-12: Severe organ dysfunction; ICU mortality ~40-50%
- SOFA 13-14: Very severe organ dysfunction; ICU mortality ~50-80%
- SOFA >= 15: Extremely severe organ dysfunction; ICU mortality >80%
- An increase of >=2 points from baseline is consistent with sepsis (Sepsis-3 definition)

## How to Run
bash
python "Sequential Organ Failure Assessment (SOFA) Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Vincent JL, et al. Use of the SOFA score to assess the incidence of organ dysfunction/failure in intensive care units. Crit Care Med. 1998;26(11):1793-1800.
- Singer M, et al. The Third International Consensus Definitions for Sepsis and Septic Shock (Sepsis-3). JAMA. 2016;315(8):801-810.
