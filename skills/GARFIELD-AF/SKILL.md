---
name: GARFIELD-AF

description: >
  Predicts mortality, ischemic stroke, and major bleeding risk at 6 months, 1 year, and 2 years 
  in patients with newly diagnosed atrial fibrillation, with and without anticoagulation therapy 
  (NOAC or VKA). Based on the GARFIELD-AF registry risk model.

inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database

outputs:
  - name: mortality_risk_no_oac
    type: string
    description: Predicted mortality risk at 2 years without oral anticoagulation
  - name: stroke_risk_no_oac
    type: string
    description: Predicted ischemic stroke risk at 2 years without oral anticoagulation
  - name: bleeding_risk_no_oac
    type: string
    description: Predicted major bleeding risk at 2 years without oral anticoagulation
  - name: mortality_risk_noac
    type: string
    description: Predicted mortality risk at 2 years with NOAC therapy
  - name: stroke_risk_noac
    type: string
    description: Predicted ischemic stroke risk at 2 years with NOAC therapy
  - name: bleeding_risk_noac
    type: string
    description: Predicted major bleeding risk at 2 years with NOAC therapy
  - name: mortality_risk_vka
    type: string
    description: Predicted mortality risk at 2 years with VKA therapy
  - name: stroke_risk_vka
    type: string
    description: Predicted ischemic stroke risk at 2 years with VKA therapy
  - name: bleeding_risk_vka
    type: string
    description: Predicted major bleeding risk at 2 years with VKA therapy
---

# GARFIELD-AF Risk Calculator

## Description
The GARFIELD-AF (Global Anticoagulant Registry in the FIELD - Atrial Fibrillation) risk calculator 
is a validated tool that simultaneously predicts the risks of all-cause mortality, non-hemorrhagic 
stroke/systemic embolism, and major bleeding (including hemorrhagic stroke) in patients with newly 
diagnosed atrial fibrillation. It provides risk estimates at 6 months, 1 year, and 2 years from 
diagnosis, stratified by anticoagulation treatment strategy (no OAC, NOAC, or VKA).

## Clinical Use Case
This calculator is used to:
- Quantify absolute stroke risk in AF patients without prior anticoagulation
- Compare predicted outcomes (mortality, stroke, bleeding) with and without anticoagulation
- Support shared decision-making about anticoagulation therapy
- Assess net clinical benefit of anticoagulation in patients with competing risks
- Identify high-risk patients who may benefit most from anticoagulation

## Input Parameters
The following variables are extracted from the EHR:

| Parameter | Source | Description |
|-----------|--------|-------------|
| Age | patient_information / examination_report | Patient age in years |
| Sex | patient_information | Male or Female |
| Weight | vital_signs | Body weight in kg |
| Heart failure | diagnostic_record | Presence of heart failure diagnosis |
| Vascular disease | diagnostic_record | Prior MI, PAD, or aortic plaque |
| Prior stroke/TIA | diagnostic_record | History of ischemic stroke or TIA |
| History of bleeding | diagnostic_record / examination_report | Prior major bleeding event |
| Carotid occlusive disease | diagnostic_record | Carotid stenosis or occlusion |
| Diabetes | diagnostic_record | Type 1 or type 2 diabetes mellitus |
| Moderate-to-severe CKD | diagnostic_record / laboratory_result | eGFR <60 or creatinine >1.5 mg/dL |
| Dementia | diagnostic_record | Diagnosis of dementia |
| Current smoker | examination_report / medical_history | Active tobacco use |
| Antiplatelet treatment | order_inpatient | Current antiplatelet therapy |
| Ethnicity | patient_information | Caucasian, Hispanic/Latino, Asian, Black/mixed/other |
| Pulse | vital_signs | Heart rate in bpm |
| Diastolic BP | vital_signs | Diastolic blood pressure in mmHg |

## Calculation Steps
1. Extract patient demographics, comorbidities, vital signs, and medication data from EHR
2. Map diagnoses to binary comorbidity flags (heart failure, vascular disease, prior stroke, 
   diabetes, CKD, dementia, bleeding history, carotid disease)
3. Determine antiplatelet and anticoagulation treatment status from medication orders
4. Compute a linear predictor score based on GARFIELD-AF risk variables
5. Apply exponential risk transformation using baseline rates and risk multipliers
6. Generate risk estimates for mortality, ischemic stroke, and major bleeding at 6 months, 
   1 year, and 2 years under three scenarios: no OAC, NOAC, and VKA
7. Apply treatment-effect modifiers: NOAC reduces stroke ~40%, increases bleeding ~15%; 
   VKA reduces stroke ~35%, increases bleeding ~25%; both reduce mortality ~15%

## Interpretation
- **High stroke risk (>2%/year without OAC)**: Anticoagulation generally recommended; 
  net clinical benefit typically favors OAC
- **Moderate stroke risk (1-2%/year)**: Individual decision based on bleeding risk and 
  patient preferences
- **Low stroke risk (<1%/year)**: Anticoagulation may not provide net benefit; 
  bleeding risk may outweigh stroke prevention
- **Elevated bleeding risk**: Consider NOAC over VKA for lower intracranial bleeding risk; 
  address modifiable bleeding risk factors (NSAID use, uncontrolled BP, anemia)

## References
- Fox KAA et al. GARFIELD-AF risk score for mortality, stroke, and bleeding within 2 years 
  in patients with atrial fibrillation. Eur Heart J Qual Care Clin Outcomes. 2022;8(2):214-226.
- Fox KAA et al. Improved risk stratification of patients with atrial fibrillation: 
  an integrated GARFIELD-AF tool. BMJ Open. 2017;7:e017157.
- GARFIELD-AF Registry: https://af.garfieldregistry.org/

## How to Run
bash
python GARFIELD-AF/scripts/main.py --patient_id <PATIENT_ID>
