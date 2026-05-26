---
name: RIETE Score for Risk of Hemorrhage in Pulmonary Embolism Treatment
description: Determines the risk of major bleeding during anticoagulant therapy for pulmonary embolism.
inputs:
  - name: recent_major_bleeding
    type: boolean
    description: Whether the patient has had recent major bleeding
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: hemoglobin
    type: float
    description: Hemoglobin in g/dL
  - name: gender
    type: string
    description: Patient gender (Male/Female) for anemia threshold
  - name: malignancy
    type: boolean
    description: Whether the patient has a history of malignancy
  - name: clinically_overt_pe
    type: boolean
    description: Whether the PE was clinically overt (evaluated for PE and diagnosed, not incidental)
  - name: age
    type: integer
    description: Patient age in years
outputs:
  - name: riete_score
    type: float
    description: Total RIETE Score indicating bleeding risk
  - name: risk_category
    type: string
    description: Risk category (Low/Intermediate/High) based on the score
---

# RIETE Score for Risk of Hemorrhage in Pulmonary Embolism Treatment

## Description
The RIETE (Registro Informatizado de Enfermedad TromboEmbólica) Score predicts the risk of major bleeding during the first 3 months of anticoagulant therapy in patients with pulmonary embolism. It helps clinicians balance the benefits of anticoagulation against bleeding risks.

## Clinical Use Case
This score is used when a patient has been diagnosed with pulmonary embolism and therapeutic anticoagulation is being considered. It helps estimate the likelihood of major bleeding events during treatment, guiding decisions about anticoagulant intensity, monitoring frequency, and whether alternative approaches should be considered.

## Calculation Steps
1. **Recent major bleeding**: +2 points if yes, 0 if no
2. **Creatinine > 1.2 mg/dL (106 µmol/L)**: +1.5 points if yes, 0 if no
3. **Anemia** (Hgb <13 g/dL for men, Hgb <12 g/dL for women): +1.5 points if yes, 0 if no
4. **Malignancy history**: +1 point if yes, 0 if no
5. **Clinically-overt pulmonary embolism** (PE diagnosed after clinical evaluation, not incidental): +1 point if yes, 0 if no
6. **Age >75**: +1 point if yes, 0 if no

**Total Score** = Sum of all applicable points (range: 0–8)

## Interpretation
| Score | Risk Category | Major Bleeding Risk |
|-------|---------------|-------------------|
| 0     | Low           | ~0.1%             |
| 0.1–2 | Low-Intermediate | Low         |
| 2.1–4 | Intermediate  | Moderate          |
| 4.1–6 | High-Intermediate | Elevated      |
| >6    | High          | High              |

- **Low risk (0)**: Initiation of anticoagulation reasonable with standard monitoring.
- **Intermediate risk**: Anticoagulation indicated; consider enhanced monitoring.
- **High risk**: Risks and benefits should be carefully weighed; alternative options should often be considered; if anticoagulation is used, close monitoring is essential.

## How to Run
bash
python RIETE Score for Risk of Hemorrhage in Pulmonary Embolism Treatment/scripts/main.py --patient_id <PATIENT_ID>


## References
- Ruíz-Giménez Arrieta N, et al. RIETE Registry. Predicting major bleeding in patients with pulmonary embolism.
- MDCalc: https://www.mdcalc.com/calc/1786/riete-score-risk-hemorrhage-pulmonary-embolism-treatment