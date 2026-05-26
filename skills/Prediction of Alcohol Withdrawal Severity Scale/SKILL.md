---
name: Prediction of Alcohol Withdrawal Severity Scale (PAWSS)
description: A 10-item validated tool predicting risk of severe (complicated) alcohol withdrawal syndrome in hospitalized patients. Score 0-10; >=4 indicates high risk.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database.
outputs:
  - name: pawss_score
    type: integer
    description: Total PAWSS score (0-10).
  - name: threshold_criteria_met
    type: boolean
    description: Whether the patient meets PAWSS threshold criteria (alcohol use within 30 days OR positive BAL on admission).
  - name: risk_level
    type: string
    description: Risk classification - Low Risk, At Risk, or High Risk.
  - name: recommendation
    type: string
    description: Clinical recommendation based on PAWSS result.
---

# Prediction of Alcohol Withdrawal Severity Scale (PAWSS)

## Description
The Prediction of Alcohol Withdrawal Severity Scale (PAWSS) is a validated 10-item clinical tool designed to predict the risk of severe (complicated) alcohol withdrawal syndrome (AWS) in hospitalized patients. It was developed by Dr. Jose R. Maldonado and colleagues to identify patients who may be appropriate candidates for prophylaxis and/or symptom-triggered therapy.

## Clinical Use Case
Use PAWSS for patients >=18 years old admitted to the hospital, with or without a known history of alcohol abuse. Do not use in patients with active or uncontrolled seizure disorder. The tool helps clinicians:
- Identify patients at risk for complicated AWS
- Determine whether prophylaxis and/or treatment is indicated
- Inform which patients may be appropriate candidates for the CIWA-Ar protocol

## Calculation Steps

### Step 1: Evaluate Threshold Criteria
The patient must meet at least ONE of the following threshold criteria to proceed:
1. **Recent alcohol use**: Has the patient consumed any amount of alcohol within the last 30 days?
2. **Positive blood alcohol level (BAL)**: Did the patient have a positive blood alcohol level upon admission?

If neither threshold criterion is met, the patient is at low risk and no further scoring is needed.

### Step 2: Score All 10 Items (1 point each)
| Item | Question | Scoring |
|------|----------|---------|
| Q1 | Has the patient consumed any alcohol within the last 30 days? | 1 = Yes |
| Q2 | Has the patient ever been in an alcohol rehab program or received AUD treatment? | 1 = Yes |
| Q3 | Has the patient ever experienced alcohol withdrawal syndrome? | 1 = Yes |
| Q4 | Has the patient ever experienced blackouts related to alcohol? | 1 = Yes |
| Q5 | Has the patient ever experienced alcohol withdrawal seizures? | 1 = Yes |
| Q6 | Has the patient ever experienced delirium tremens (DTs)? | 1 = Yes |
| Q7 | Has the patient combined alcohol with "downers" (benzodiazepines, barbiturates, etc.)? | 1 = Yes |
| Q8 | Has the patient combined alcohol with any other substance? | 1 = Yes |
| Q9 | Did the patient have a positive BAL on admission? | 1 = Yes |
| Q10 | Does the patient show evidence of autonomic hyperactivity? | 1 = Yes |

### Step 3: Interpret Results
- **Threshold NOT met**: Low risk for severe alcohol withdrawal. Standard monitoring; no specific withdrawal prophylaxis required.
- **Threshold met, PAWSS < 4**: At risk for alcohol withdrawal. Place on symptom-triggered therapy; consider CIWA-Ar protocol.
- **PAWSS >= 4**: HIGH RISK for complicated AWS. Prophylaxis and/or treatment strongly indicated.

### Data Sources (EHR)
- **Alcohol use history & clinical context**: `admission_record.personal_history`, `admission_record.document_content`, `admission_record.present_illness`, `admission_record.past_medical_history`
- **Blood alcohol level**: `laboratory_result` table for ethanol levels
- **Autonomic hyperactivity**: `vital_signs` table (HR, BP, temperature) + clinical text for diaphoresis, tremor, agitation

## Interpretation
- **PAWSS 0 (threshold not met)**: Low risk. No withdrawal prophylaxis indicated.
- **PAWSS 1-3 (threshold met)**: At risk. Symptom-triggered therapy recommended.
- **PAWSS >= 4**: High risk for complicated AWS. Prophylaxis and/or treatment strongly indicated.

## Critical Actions
- PAWSS Scores >= 4 suggest high risk for complicated AWS. Prophylaxis and/or treatment may be indicated.
- Subjects at risk for alcohol withdrawal should be placed on symptom-triggered therapy.
- May be used to inform which patients may be appropriate candidates for the CIWA-Ar protocol.

## References
- Maldonado JR, Sher Y, Ashouri JF, et al. The "Prediction of Alcohol Withdrawal Severity Scale" (PAWSS): Systematic Literature Review and Pilot Study of a New Scale for the Prediction of Complicated Alcohol Withdrawal Syndrome. *Alcohol*. 2014;48(4):375-390. PMID: 24657098.
- Maldonado JR, Sher Y, Das S, et al. Prospective Validation Study of the Prediction of Alcohol Withdrawal Severity Scale (PAWSS) in Medically Ill Inpatients. *Alcohol Alcohol*. 2015;50(5):509-518. PMID: 25999438.

## How to Run
bash
python "Prediction of Alcohol Withdrawal Severity Scale/scripts/main.py" --patient_id <PATIENT_ID>

