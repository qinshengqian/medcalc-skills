---
name: Surgery in Asymptomatic Aortic Stenosis
description: >
  Evaluates whether a patient with severe aortic stenosis meets ACC/AHA guideline
  criteria for surgical intervention (AVR) in the setting of asymptomatic or
  equivocally symptomatic severe AS. Assesses Class IIa triggers including
  very severe AS, elevated BNP, rapid progression, LV hypertrophy, pulmonary
  hypertension, and reduced LVEF. Also flags if the patient is already symptomatic
  (Class I indication).
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: criteria_met
    type: string
    description: List of criteria met for surgery in asymptomatic severe AS
  - name: recommendation
    type: string
    description: Overall recommendation based on guideline criteria
---

# Surgery in Asymptomatic Aortic Stenosis

## Description
This calculator systematically evaluates the ACC/AHA guideline criteria for aortic valve replacement (AVR) in patients with severe aortic stenosis who are asymptomatic or have equivocal symptoms. It assesses multiple Class IIa triggers that may justify early surgical intervention.

## Clinical Use Case
Used when a patient has been diagnosed with severe aortic stenosis (AVA ≤1.0 cm², Vmax ≥4.0 m/s, or mean gradient ≥40 mmHg) but is not clearly symptomatic, or when evaluating additional high-risk features that strengthen the case for intervention.

## Calculation Steps

### Step 1: Confirm Severe AS
- AVA ≤1.0 cm²
- Peak jet velocity ≥4.0 m/s
- Mean transvalvular gradient ≥40 mmHg

### Step 2: Evaluate Class IIa Criteria for Surgery in Asymptomatic Severe AS

1. **Very Severe AS**: Peak jet velocity ≥5.0 m/s → AVR reasonable (Class IIa)
2. **Abnormal Exercise Test**: Symptom development, BP drop, or arrhythmias during exercise → AVR indicated (Class I if symptomatic on exercise)
3. **Elevated BNP**: BNP >3x age/sex-adjusted normal (or markedly elevated NT-proBNP) → AVR reasonable (Class IIa)
4. **Rapid Progression**: Increase in peak velocity ≥0.3 m/s/year → AVR reasonable (Class IIa)
5. **Excessive LV Hypertrophy**: Septal or posterior wall thickness ≥15 mm → AVR reasonable (Class IIa)
6. **Pulmonary Hypertension**: Estimated RVSP >60 mmHg at rest → AVR reasonable (Class IIa)
7. **Reduced LVEF**: LVEF <50% → AVR indicated (Class I)

### Step 3: Check for Symptomatic Status
- If the patient IS symptomatic (NYHA II-IV, syncope, angina), AVR is Class I indication
- Symptomatic severe AS supersedes the asymptomatic criteria

## Interpretation
- **Class I (Symptomatic)**: AVR strongly indicated for any symptomatic severe AS
- **Class IIa (Asymptomatic with triggers)**: AVR reasonable when one or more criteria are met
- **Watchful waiting**: If no criteria met, continue surveillance with serial echo every 6-12 months

## References
- Otto CM, et al. 2020 ACC/AHA Guideline for the Management of Patients With Valvular Heart Disease. Circulation. 2021;143(5):e72-e227.
- Vahanian A, et al. 2021 ESC/EACTS Guidelines for the Management of Valvular Heart Disease. Eur Heart J. 2022;43(7):561-632.

## How to Run
bash
python "Surgery in Asymptomatic Aortic Stenosis/scripts/main.py" --patient_id <PATIENT_ID>
