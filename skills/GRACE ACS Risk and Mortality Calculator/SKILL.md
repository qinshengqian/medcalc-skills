---
name: GRACE ACS Risk and Mortality Calculator
description: Estimates in-hospital and 6-month mortality for patients with acute coronary syndrome (ACS) using the GRACE point-based scoring system.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: killip_class
    type: integer
    description: Killip class (1=No CHF, 2=Rales/JVD, 3=Pulmonary edema, 4=Cardiogenic shock)
  - name: cardiac_arrest
    type: boolean
    description: Whether cardiac arrest occurred at admission
  - name: st_deviation
    type: boolean
    description: Whether ST segment deviation is present on ECG
  - name: enzymes_elevated
    type: boolean
    description: Whether cardiac enzymes (troponin) are elevated
outputs:
  - name: grace_score
    type: integer
    description: Total GRACE score in points
  - name: in_hospital_mortality
    type: float
    description: Estimated in-hospital mortality risk as a percentage
  - name: six_month_mortality
    type: float
    description: Estimated 6-month post-discharge mortality risk as a percentage
  - name: risk_stratum
    type: string
    description: Risk stratification category (Low, Intermediate, or High risk)
---

# GRACE ACS Risk and Mortality Calculator

## Description
The GRACE (Global Registry of Acute Coronary Events) ACS Risk and Mortality Calculator estimates admission-to-6-month mortality for patients with acute coronary syndrome. The GRACE score uses a validated point-based scoring system with eight routinely obtained clinical variables to provide prognostic information and support risk stratification for early invasive strategy decisions.

## Clinical Use Case
This calculator is used for patients presenting with acute coronary syndrome (STEMI, NSTEMI, or unstable angina) to:
- Quantify in-hospital and 6-month post-discharge mortality risk
- Guide decisions regarding early invasive strategy (score >140 indicates high risk per ESC/ACC/AHA guidelines)
- Frame the urgency of intervention for patients and families
- Determine the intensity of monitoring and care during hospitalization

## Calculation Steps
1. **Extract clinical variables** from the EHR:
   - Age (from examination_report patient_age or patient_information birth_date)
   - Heart rate (from vital_signs)
   - Systolic blood pressure (from vital_signs)
   - Creatinine in mg/dL (from laboratory_result)
   - Killip class (from diagnostic_record or admission_record text analysis)
   - Cardiac arrest at admission (from admission_record text analysis)
   - ST segment deviation on ECG (from examination_report ECG findings)
   - Elevated cardiac enzymes/troponin (from laboratory_result)

2. **Assign points** using the GRACE scoring lookup tables:
   - Age: 0 pts (<40) to 100 pts (≥90)
   - Heart rate: 0 pts (<50) to 46 pts (≥200)
   - Systolic BP: 0 pts (≥160) to 63 pts (<80) — inverse relationship
   - Creatinine: 2 pts (<0.4) to 41 pts (≥4.0)
   - Killip class: 0 pts (I), 21 pts (II), 42 pts (III), 63 pts (IV)
   - Cardiac arrest at admission: 43 pts if present
   - ST segment deviation: 30 pts if present
   - Elevated cardiac enzymes: 15 pts if present

3. **Sum points** to obtain the total GRACE score (range approximately 0–373).

4. **Look up mortality estimates** from GRACE registry tables:
   - In-hospital mortality: ranges from <1% (score ≤65) to >26% (score >200)
   - 6-month post-discharge mortality: ranges from ~1% (score ≤70) to >34% (score >210)

5. **Risk stratification** based on total GRACE score:
   - Low risk: score ≤109
   - Intermediate risk: score 110–140
   - High risk: score >140

## Interpretation
- **High risk (GRACE score >140)**: Patients should receive early invasive strategy within 24 hours, aggressive guideline-directed medical therapy, intensive monitoring (telemetry, serial troponins), and close outpatient follow-up upon discharge. In-hospital mortality ~4–27% depending on score.
- **Intermediate risk (GRACE score 110–140)**: Patients should receive invasive strategy within 72 hours with standard monitoring. In-hospital mortality ~2–4%.
- **Low risk (GRACE score ≤109)**: Patients may be considered for selective invasive strategy with routine monitoring. In-hospital mortality <2%.

Per ESC 2023 and ACC/AHA 2025 guidelines, a GRACE score >140 identifies high-risk patients who benefit from early invasive strategy.

## References
- Fox KAA et al. GRACE Score for Acute Coronary Syndrome Prognosis. Eur Heart J 2004;25:2445-2456.
- Fox KAA et al. GRACE 2.0 Score Update (2014).
- ESC 2023 Guidelines for the management of acute coronary syndromes.
- ACC/AHA 2025 Guidelines for acute coronary syndrome management.
- MDCalc: GRACE ACS Risk and Mortality Calculator (https://www.mdcalc.com/calc/1099/grace-acs-risk-mortality-calculator)

## How to Run
bash
python "GRACE ACS Risk and Mortality Calculator/scripts/main.py" --patient_id <PATIENT_ID>
