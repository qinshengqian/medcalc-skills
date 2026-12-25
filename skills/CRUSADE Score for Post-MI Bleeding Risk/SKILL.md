---
name: CRUSADE Score for Post-MI Bleeding Risk
description: Stratifies in-hospital major bleeding risk in patients with NSTEMI who are undergoing anticoagulation.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier for the patient in the EHR database.
outputs:
  - name: crusade_score
    type: integer
    description: The total CRUSADE bleeding risk score (0-100).
  - name: risk_category
    type: string
    description: Bleeding risk category (Very Low, Low, Moderate, High, Very High).
  - name: crcl
    type: float
    description: Estimated creatinine clearance in mL/min using Cockcroft-Gault equation.
---

# CRUSADE Score for Post-MI Bleeding Risk

## Description
The CRUSADE (Can Rapid risk stratification of Unstable angina patients Suppress ADverse outcomes with Early implementation of the ACC/AHA guidelines) bleeding score was developed to stratify baseline risk of major bleeding in community-treated NSTEMI patients. It helps support optimal treatment selection by quantifying bleeding risk before initiating antithrombotic therapy.

## Clinical Use Case
Use this calculator for patients presenting with NSTEMI who are candidates for anticoagulation and invasive management, to assess their risk of in-hospital major bleeding and guide decisions about antithrombotic dosing, access site selection, and treatment intensity.

## Calculation Steps
1. **Obtain patient variables**: heart rate, systolic blood pressure, hematocrit, serum creatinine, sex, signs of CHF at presentation, history of vascular disease, history of diabetes mellitus.
2. **Calculate creatinine clearance (CrCl)** using the Cockcroft-Gault equation:
   - Males: CrCl = ((140 - age) × weight_kg) / (72 × SCr)
   - Females: CrCl = ((140 - age) × weight_kg × 0.85) / (72 × SCr)
3. **Determine signs of CHF** from both diagnostic records and examination reports (searching for terms including: heart failure, CHF, S3, rales, crackles, pulmonary congestion/edema, LV dysfunction, reduced LVEF, hypokinesis, wall motion abnormality, Killip class).
4. **Assign points** for each variable:
   - **Sex**: Female = +8, Male = 0
   - **Heart Rate** (bpm): <70 = 0, 70-89 = 5, 90-109 = 14, 110-149 = 22, ≥150 = 34
   - **Systolic BP** (mmHg): ≥160 = 0, 120-159 = 3, 90-119 = 8, 80-89 = 11, <80 = 15
   - **Hematocrit** (%): ≥43 = 0, 36-42 = 4, 31-35 = 8, 25-30 = 11, <25 = 16
   - **CrCl** (mL/min): ≥90 = 0, 60-89 = 3, 30-59 = 8, 15-29 = 12, <15 = 14
   - **Signs of CHF**: Yes = +7, No = 0
   - **History of vascular disease**: Yes = +6, No = 0
   - **History of diabetes mellitus**: Yes = +6, No = 0
4. **Sum all points** to get the total CRUSADE score.
5. **Determine risk category**:
   - ≤20: Very Low Risk
   - 21-30: Low Risk
   - 31-40: Moderate Risk
   - 41-50: High Risk
   - >50: Very High Risk

## Interpretation
- **Very Low Risk (≤20)**: In-hospital major bleeding rate ~3.1%. Standard antithrombotic protocols generally appropriate.
- **Low Risk (21-30)**: In-hospital major bleeding rate ~5.5%. Standard protocols with routine monitoring.
- **Moderate Risk (31-40)**: In-hospital major bleeding rate ~8.6%. Consider dose adjustments and closer monitoring.
- **High Risk (41-50)**: In-hospital major bleeding rate ~11.9%. Consider radial access, dose-adjusted anticoagulants, and avoidance of redundant antithrombotic combinations.
- **Very High Risk (>50)**: In-hospital major bleeding rate ~19.5%. Maximize bleeding avoidance strategies; strongly consider radial access, reduced anticoagulant dosing, and minimize duration of dual antiplatelet therapy if possible.

## How to Run
bash
python "CRUSADE Score for Post-MI Bleeding Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Subherwal S, Bach RG, Chen AY, et al. Baseline risk of major bleeding in non-ST-segment-elevation myocardial infarction: the CRUSADE (Can Rapid risk stratification of Unstable angina patients Suppress ADverse outcomes with Early implementation of the ACC/AHA Guidelines) bleeding score. Circulation. 2009;119(14):1873-1882.
- Alexander KP, Chen AY, Roe MT, et al. Excess dosing of antiplatelet and antithrombin agents in the treatment of non-ST-segment elevation acute coronary syndromes. JAMA. 2005;294(24):3108-3116.