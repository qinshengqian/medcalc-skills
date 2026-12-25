---
name: Sepsis-Induced Coagulopathy (SIC) Score
description: Predicts likelihood of sepsis-induced coagulopathy based on INR, platelet count, and a subset of the SOFA score (respiratory, cardiovascular, hepatic, and renal components).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: sic_score
    type: integer
    description: Total SIC Score (range 0-6). A score of 4 or more indicates Sepsis-Induced Coagulopathy.
  - name: inr_points
    type: integer
    description: Points assigned based on INR value.
  - name: platelet_points
    type: integer
    description: Points assigned based on platelet count.
  - name: sofa_sum_points
    type: integer
    description: Points assigned based on the sum of respiratory, cardiovascular, hepatic, and renal SOFA components.
  - name: sic_diagnosis
    type: string
    description: Whether the patient meets SIC criteria (score >= 4).
---

# Sepsis-Induced Coagulopathy (SIC) Score

## Description
The SIC Score, proposed by Iba et al. (2017) and endorsed by the ISTH, is a validated clinical scoring system designed to identify sepsis-induced coagulopathy at an early stage. It integrates coagulation parameters (INR, platelet count) with organ dysfunction metrics (a subset of the SOFA score) to determine whether a septic patient has developed clinically significant coagulopathy.

## Clinical Use Case
- Use in any patient with confirmed sepsis who has abnormal coagulation parameters.
- Helps differentiate benign coagulation abnormalities from progressive sepsis-induced coagulopathy that may evolve toward overt DIC.
- Guides decisions on transfusion strategy, anticoagulation, and intensity of source control.

## Calculation Steps

### Step 1: INR Points
| INR | Points |
|-----|--------|
| ≤ 1.2 | 0 |
| > 1.2 to 1.4 | 1 |
| > 1.4 | 2 |

### Step 2: Platelet Count Points
| Platelet Count (×10⁹/L) | Points |
|--------------------------|--------|
| ≥ 150 | 0 |
| 100 to < 150 | 1 |
| < 100 | 2 |

### Step 3: Total SOFA Component Points
Sum the following four SOFA components (respiratory, cardiovascular, hepatic, renal) using the standard SOFA scoring criteria:

**Respiratory SOFA** (PaO₂/FiO₂ ratio):
- ≥ 400: 0 | < 400: 1 | < 300: 2 | < 200 (with respiratory support): 3 | < 100 (with respiratory support): 4

**Cardiovascular SOFA** (MAP / vasopressors):
- MAP ≥ 70: 0 | MAP < 70: 1 | Dopamine ≤5 or dobutamine any dose: 2 | Dopamine >5 or epinephrine ≤0.1 or norepinephrine ≤0.1: 3 | Dopamine >15 or epinephrine >0.1 or norepinephrine >0.1: 4

**Hepatic SOFA** (Total bilirubin, mg/dL):
- < 1.2: 0 | 1.2–1.9: 1 | 2.0–5.9: 2 | 6.0–11.9: 3 | ≥ 12.0: 4

**Renal SOFA** (Creatinine, mg/dL, or urine output):
- < 1.2: 0 | 1.2–1.9: 1 | 2.0–3.4: 2 | 3.5–4.9: 3 | ≥ 5.0 or UOP < 200 mL/day: 4

| Sum of 4 SOFA Components | Points |
|--------------------------|--------|
| 0 | 0 |
| 1 | 1 |
| ≥ 2 | 2 |

### Step 4: Total SIC Score
SIC Score = INR Points + Platelet Points + SOFA Sum Points

### Interpretation
- **Score ≥ 4**: Diagnosis of Sepsis-Induced Coagulopathy (SIC)
- **Score < 4**: SIC not likely
- Patients with confirmed SIC should be evaluated for overt DIC using the ISTH DIC Score.

## How to Run
bash
python "Sepsis-Induced Coagulopathy (SIC) Score/scripts/main.py" --patient_id <PATIENT_ID> [--fio2 <FIO2_PERCENT>]

The `--fio2` argument is optional. Use it to supply the FiO2 value (in percent, e.g., 80) when it is not available in the EHR database. If FiO2 is found in lab results or exam reports, the override is ignored.


## References
1. Iba T, Levy JH, Warkentin TE, et al. New criteria for sepsis-induced coagulopathy (SIC) following the 2016 Sepsis-3 definitions. *Thromb Res*. 2017;155:25-30.
2. Taylor FB Jr, Toh CH, Hoots WK, et al. Towards definition, clinical and laboratory criteria, and a scoring system for disseminated intravascular coagulation. *Thromb Haemost*. 2001;86(5):1327-1330.
