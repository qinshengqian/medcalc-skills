---
name: HAS-BLED Score for Major Bleeding Risk
description: Assesses risk of major bleeding in patients on anticoagulation for atrial fibrillation
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: has_bled_score
    type: integer
    description: Total HAS-BLED score (0-9)
  - name: risk_category
    type: string
    description: Bleeding risk category (Low/Moderate/High)
  - name: component_details
    type: string
    description: Detailed breakdown of each HAS-BLED component
---

# HAS-BLED Score for Major Bleeding Risk

## Description
The HAS-BLED score assesses the risk of major bleeding in patients with atrial fibrillation who are being considered for anticoagulation therapy. It helps identify modifiable risk factors and guides clinical decision-making.

## Clinical Use Case
Used in patients with atrial fibrillation to evaluate bleeding risk before initiating or continuing anticoagulation therapy. It complements stroke risk scores (CHA₂DS₂-VASc) to inform the overall risk-benefit assessment.

## Calculation Steps
The HAS-BLED score assigns 1 point for each of the following:

| Letter | Factor | Criteria |
|--------|--------|----------|
| H | Hypertension | Systolic BP >160 mmHg |
| A | Abnormal renal function | Chronic dialysis, renal transplant, or serum creatinine ≥2.26 mg/dL (200 µmol/L) |
| A | Abnormal liver function | Cirrhosis or bilirubin >2× normal with AST/ALT/AP >3× normal |
| S | Stroke | Prior stroke, TIA, or systemic embolism history |
| B | Bleeding | Prior major bleeding, or predisposition to bleeding including anemia (Hb <13 g/dL males / <12 g/dL females, or anemia diagnosis) |
| L | Labile INR | Unstable/high INRs or time in therapeutic range <60% (only applies to warfarin users) |
| E | Elderly | Age >65 years |
| D | Drugs | Concomitant use of antiplatelet agents or NSAIDs |
| D | Drinks | Alcohol consumption ≥8 drinks/week |

**Total Score = sum of all applicable points (0-9)**

## Interpretation
| Score | Risk Category | Clinical Implication |
|-------|--------------|---------------------|
| 0-1 | Low | Low bleeding risk; anticoagulation generally safe |
| 2 | Moderate | Moderate risk; address modifiable factors; anticoagulation still indicated with caution |
| ≥3 | High | High bleeding risk; review and correct modifiable risk factors; consider alternative strategies |

**Important**: A high HAS-BLED score should NOT automatically preclude anticoagulation. Instead, it should prompt identification and correction of modifiable risk factors (e.g., uncontrolled BP, NSAID use, alcohol excess).

## References
- Pisters R, et al. A novel user-friendly score (HAS-BLED) to assess 1-year risk of major bleeding in patients with atrial fibrillation. Chest. 2010;138(5):1093-1100.
- European Society of Cardiology Guidelines for the management of atrial fibrillation.

## How to Run
bash
python "HAS-BLED Score for Major Bleeding Risk/scripts/main.py" --patient_id <PATIENT_ID>
