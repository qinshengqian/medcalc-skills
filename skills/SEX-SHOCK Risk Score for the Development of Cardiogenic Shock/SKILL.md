---
name: SEX-SHOCK Risk Score for the Development of Cardiogenic Shock
description: Estimates the risk of in-hospital cardiogenic shock in patients with acute coronary syndrome (ACS).
inputs:
  - name: age_gt_70
    type: boolean
    description: Whether the patient is older than 70 years
  - name: sex
    type: string
    description: Patient sex (Male or Female)
  - name: pci_received
    type: boolean
    description: Whether the patient received PCI
  - name: glycemia_gt_10
    type: boolean
    description: Whether glycemia >10 mmol/L
  - name: sbp_lt_125_and_pp_lt_45
    type: boolean
    description: Whether SBP <125 mmHg AND pulse pressure <45 mmHg
  - name: heart_rate_gt_90
    type: boolean
    description: Whether heart rate >90/min
  - name: killip_class_iii
    type: boolean
    description: Whether Killip Classification is class III
  - name: cardiac_arrest
    type: boolean
    description: Whether presentation was as cardiac arrest
  - name: lvef
    type: integer
    description: Left-ventricular ejection fraction (%)
  - name: st_elevation
    type: boolean
    description: Whether ST-segment elevation is present on ECG
  - name: crp
    type: float
    description: C-reactive protein (mg/L)
outputs:
  - name: score
    type: float
    description: SEX-SHOCK Risk Score
  - name: probability_shock
    type: float
    description: Estimated probability of in-hospital cardiogenic shock (%)
---

# SEX-SHOCK Risk Score for the Development of Cardiogenic Shock

## Description
The SEX-SHOCK Risk Score estimates the risk of in-hospital cardiogenic shock in patients with acute coronary syndrome (ACS). It was developed using sex-specific prediction models and incorporates clinical, laboratory, and echocardiographic variables available at the time of initial presentation.

## Clinical Use Case
This score is used to identify ACS patients at high risk of developing cardiogenic shock, who may benefit from an early invasive approach and/or closer monitoring. It should be used in conjunction with clinical judgment.

## Calculation Steps
1. **Age >70 years**: Yes = 1, No = 0
2. **Sex**: Female = 1, Male = 0
3. **Received PCI**: No = 1, Yes = 0
4. **Glycemia >10 mmol/L**: Yes = 1, No = 0
5. **SBP <125 and PP <45 mmHg**: Yes = 1, No = 0
6. **Heart rate >90/min**: Yes = 1, No = 0
7. **Killip class III**: Yes = 1, No = 0
8. **Presentation as cardiac arrest**: Yes = 1, No = 0
9. **LVEF**: <35% = 2, 35-50% = 1, >50% = 0
10. **ST-segment elevation**: Yes = 1, No = 0
11. **CRP (mg/L)**: Continuous variable, weighted as 0.027 per mg/L

**Total Score** = Sum of all component scores (including CRP contribution of 0.027 × CRP)

**Probability of cardiogenic shock**: log-odds = -1.956 + 0.667 × score; probability = 1 / (1 + exp(-log-odds))

## Interpretation
- Higher scores indicate greater risk of in-hospital cardiogenic shock
- The score facilitates early identification of high-risk ACS patients
- May guide clinical decision-making regarding monitoring intensity and hemodynamic support preparedness

## References
- Wang Y, Kraler S, et al. Sex-specific prediction of cardiogenic shock after acute coronary syndromes: the SEX-SHOCK score. European Heart Journal, 2024.
- MDCalc: https://www.mdcalc.com/calc/10563/sex-shock-risk-score-development-cardiogenic-shock

## How to Run
bash
python "SEX-SHOCK Risk Score for the Development of Cardiogenic Shock/scripts/main.py" --patient_id <PATIENT_ID>
