---
name: ASA Physical Status/ASA Classification
description: Classifies a patient's preoperative physical status using the American Society of Anesthesiologists (ASA) Physical Status Classification System based on comorbidities, functional status, and lab/vital sign data from the EHR.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: asa_class
    type: string
    description: The ASA Physical Status class (ASA I through ASA VI)
  - name: asa_description
    type: string
    description: The full description of the assigned ASA class
  - name: reasoning
    type: string
    description: Clinical reasoning explaining the classification decision
---

# ASA Physical Status/ASA Classification

## Description
The ASA Physical Status Classification System is used to assess a patient's preoperative fitness and systemic disease burden. It classifies patients into one of six categories (ASA I through ASA VI) based on their overall health status, comorbidities, and the severity of any systemic disease.

## Clinical Use Case
This calculator is used during preoperative assessment to communicate a patient's baseline physiologic reserve and systemic illness burden to the surgical and anesthesia teams. It helps guide perioperative risk stratification, decision-making, and resource planning.

## ASA Classification Definitions

| ASA Class | Description |
|-----------|-------------|
| ASA I | A normal healthy patient |
| ASA II | A patient with mild systemic disease |
| ASA III | A patient with severe systemic disease |
| ASA IV | A patient with severe systemic disease that is a constant threat to life |
| ASA V | A moribund patient who is not expected to survive without the operation |
| ASA VI | A declared brain-dead patient whose organs are being removed for donor purposes |

## Calculation Steps

1. **Retrieve patient data**: Query the EHR for demographics (age), diagnoses, lab results, vital signs, and admission record details.
2. **Identify comorbidities**: Parse diagnostic records to identify systemic diseases (diabetes, hypertension, CKD, heart disease, COPD, etc.).
3. **Assess severity**: Evaluate lab results (creatinine, hemoglobin, NT-proBNP) and vital signs to gauge disease severity and control.
4. **Assess functional status**: Review admission notes for functional capacity, exercise tolerance, and independence in ADLs.
5. **Classify**: Apply the ASA classification based on the number and severity of systemic diseases:
   - **ASA I**: No comorbidities, healthy patient
   - **ASA II**: Mild systemic disease (well-controlled chronic conditions without functional limitation, e.g., treated HTN, diet-controlled DM, mild obesity, smoking)
   - **ASA III**: Severe systemic disease (conditions causing some functional limitation but not a constant threat to life, e.g., DM on insulin, CKD stage 3+, stable CAD, moderate COPD, cancer with systemic effects)
   - **ASA IV**: Severe systemic disease that is a constant threat to life (e.g., unstable CAD, decompensated CHF, recent MI, severe COPD, end-stage renal disease)
   - **ASA V**: Moribund, not expected to survive 24 hours without surgery
   - **ASA VI**: Brain-dead organ donor
6. **Add emergency modifier ('E')**: If the surgery is emergent, append 'E' to the ASA class.

## Interpretation
- ASA I-II: Generally low perioperative risk
- ASA III: Intermediate risk; requires careful perioperative planning
- ASA IV-V: High risk; significant chance of perioperative complications
- ASA VI: Organ donation scenario

## References
- American Society of Anesthesiologists. "ASA Physical Status Classification System." Last approved October 2020.
- https://www.asahq.org/standards-and-guidelines/asa-physical-status-classification-system

## How to Run
bash
python "ASA Physical Status-ASA Classification/scripts/main.py" --patient_id <PATIENT_ID>
