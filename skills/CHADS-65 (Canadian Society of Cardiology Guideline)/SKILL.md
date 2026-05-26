---
name: CHADS-65 (Canadian Society of Cardiology Guideline)
description: Guides antithrombotic therapy for patients with nonvalvular atrial fibrillation or atrial flutter by determining eligibility for oral anticoagulation based on age and CHADS2 risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: age_ge_65
    type: boolean
    description: Whether the patient is aged 65 years or older
  - name: chads2_score
    type: integer
    description: The CHADS2 score (0-4) based on heart failure, hypertension, diabetes, and prior stroke/TIA
  - name: chads2_ge_1
    type: boolean
    description: Whether the CHADS2 score is 1 or greater
  - name: chads_65_positive
    type: boolean
    description: Whether the patient meets CHADS-65 criteria for oral anticoagulation (age >= 65 OR CHADS2 >= 1)
  - name: recommendation
    type: string
    description: Clinical recommendation based on the CHADS-65 result
---

# CHADS-65 (Canadian Society of Cardiology Guideline)

## Description
The CHADS-65 algorithm is a clinical decision rule developed by the Canadian Cardiovascular Society (CCS) to guide antithrombotic therapy for patients with nonvalvular atrial fibrillation or atrial flutter. It simplifies stroke risk stratification by recommending oral anticoagulation (OAC) for patients who are either aged ≥65 years OR have a CHADS₂ score ≥1.

## Clinical Use Case
This tool is used when evaluating patients with nonvalvular atrial fibrillation or atrial flutter to determine whether oral anticoagulation is indicated for stroke prevention. It is particularly relevant for clinicians deciding between antiplatelet therapy, anticoagulation, or no therapy.

## Calculation Steps
1. **Determine age criterion**: Check if the patient is aged ≥65 years.
2. **Calculate CHADS₂ score** (0-4 points, 1 point each):
   - **C** – Congestive heart failure (or left ventricular dysfunction): 1 point
   - **H** – Hypertension: 1 point
   - **A** – Age ≥75 years: 1 point (note: this component is part of CHADS₂ but the CHADS-65 algorithm uses age ≥65 as a separate overarching criterion)
   - **D** – Diabetes mellitus: 1 point
   - **S₂** – Prior Stroke or TIA: 2 points
   
   *Important*: In the CHADS-65 algorithm, the CHADS₂ components used to determine eligibility for patients <65 years are: heart failure, hypertension, diabetes, and prior stroke/TIA. Each is worth 1 point for the purpose of meeting the CHADS₂ ≥1 threshold.
3. **Apply CHADS-65 rule**: The patient is CHADS-65 positive (OAC recommended) if:
   - Age ≥65 years, OR
   - CHADS₂ score ≥1

## Interpretation
- **CHADS-65 Positive**: Oral anticoagulation therapy (DOAC preferred over warfarin for nonvalvular AF) is recommended for stroke and systemic embolism prevention.
- **CHADS-65 Negative** (age <65 AND CHADS₂ = 0): Consider antiplatelet therapy if coronary artery disease or peripheral artery disease is present; otherwise, no antithrombotic therapy may be needed.
- Always evaluate bleeding risk (e.g., HAS-BLED score) before prescribing anticoagulation.
- Modify any reversible bleeding risk factors if possible.

## References
- Andrade JG, Aguilar M, Atzema C, et al. The 2020 Canadian Cardiovascular Society/Canadian Heart Rhythm Society Comprehensive Guidelines for the Management of Atrial Fibrillation. Can J Cardiol. 2020;36(12):1847-1948.
- MDCalc CHADS-65: https://www.mdcalc.com/calc/10479/chads-65-canadian-society-of-cardiology
- CCS AF Guidelines Pocket Guide: https://ccs.ca/app/uploads/2020/11/AF_Gui_2018_PG_EN_web.pdf

## How to Run
bash
python "CHADS-65 (Canadian Society of Cardiology Guideline)/scripts/main.py" --patient_id <PATIENT_ID>
