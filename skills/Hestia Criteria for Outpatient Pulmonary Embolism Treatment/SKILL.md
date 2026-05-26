---
name: Hestia Criteria for Outpatient Pulmonary Embolism Treatment
description: Identifies low-risk PE patients safe for outpatient treatment by evaluating 11 clinical criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: hestia_score
    type: integer
    description: Total number of positive Hestia criteria (0 = eligible for outpatient treatment)
  - name: eligibility
    type: string
    description: Whether the patient is eligible for outpatient treatment (Low risk if score 0, Not eligible if score >0)
  - name: positive_criteria
    type: list
    description: List of Hestia criteria that are positive (reasons for inpatient admission)
---

# Hestia Criteria for Outpatient Pulmonary Embolism Treatment

## Description
The Hestia Criteria is a validated clinical decision rule used to identify patients with acute pulmonary embolism (PE) who may be safely managed as outpatients. It consists of 11 items that assess hemodynamic stability, bleeding risk, oxygen and analgesia requirements, renal and hepatic function, anticoagulation status, pregnancy, HIT history, and social support.

## Clinical Use Case
Use in hemodynamically stable patients with acute pulmonary embolism to determine eligibility for outpatient treatment. This tool helps justify avoiding inpatient hospitalization when all criteria are negative (score = 0).

## Calculation Steps
1. **Hemodynamic instability**: SBP <100 mmHg AND HR >100, needing ICU care, or by clinician judgment
2. **Thrombolysis or embolectomy needed**: For reasons other than hemodynamic instability
3. **Active bleeding or high bleeding risk**: GI bleeding or surgery ≤2 weeks, stroke ≤1 month, bleeding disorder, platelet count <75×10⁹/L, uncontrolled HTN (SBP >180 or DBP >110), or by clinician judgment
4. **Supplemental oxygen >24 hrs**: Needed to maintain SaO₂ >90%
5. **PE diagnosed while on anticoagulation**: Already on anticoagulant therapy at time of PE diagnosis
6. **Severe pain needing IV analgesia >24 hr**: Requiring intravenous pain medication for more than 24 hours
7. **Medical or social reason for admission >24 hr**: Infection, malignancy, insufficient home support system
8. **Creatinine clearance <30 mL/min**: Calculated using Cockcroft-Gault equation
9. **Severe liver impairment**: By clinician judgment
10. **Pregnant**: Current pregnancy
11. **Documented HIT history**: Heparin-induced thrombocytopenia

Each positive criterion scores +1 point. A total score of 0 indicates the patient is eligible for outpatient treatment.

## Interpretation
- **Score = 0 (Low risk)**: Patient eligible for outpatient treatment (0% mortality, 2% VTE recurrence)
- **Score >0 (Not eligible)**: Patient requires inpatient admission; at least one criterion precludes safe outpatient management

## How to Run
bash
python "Hestia Criteria for Outpatient Pulmonary Embolism Treatment/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Zondag W, et al. Hestia criteria can safely select patients with pulmonary embolism for outpatient treatment irrespective of right ventricular function. J Thromb Haemost. 2013.
- Zondag W, et al. Outpatient treatment in patients with acute pulmonary embolism: the Hestia Study. J Thromb Haemost. 2011.
- MDCalc: https://www.mdcalc.com/calc/3918/hestia-criteria-outpatient-pulmonary-embolism-treatment