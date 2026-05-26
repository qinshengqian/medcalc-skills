---
name: Edmonton Obesity Staging System (EOSS)
description: Stratifies the presence and severity of obesity-related health impairments across metabolic, physical, and psychological domains to determine overall obesity stage (0-4).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for diagnoses, examination findings, and clinical data.
outputs:
  - name: metabolic_score
    type: integer
    description: Severity of obesity-related metabolic risk factors (0=none, 1=subclinical, 2=established, 3=significant end-organ damage, 4=severe/end-stage).
  - name: physical_score
    type: integer
    description: Severity of obesity-related physical symptoms or functional limitations (0=none, 1=mild, 2=moderate, 3=significant, 4=severe/disabling).
  - name: psychological_score
    type: integer
    description: Severity of obesity-related psychological symptoms (0=none, 1=mild, 2=moderate, 3=significant, 4=severe/disabling).
  - name: eoss_stage
    type: integer
    description: Overall EOSS stage (0-4), determined by the highest domain score, representing the severity of obesity-related health burden.
---

# Edmonton Obesity Staging System (EOSS)

## Description
The Edmonton Obesity Staging System (EOSS) is a validated clinical staging system that classifies obese individuals into 5 stages (0-4) based on the presence and severity of obesity-related comorbidities across three domains: metabolic, physical, and psychological. Unlike BMI alone, EOSS captures the actual health impact of obesity and has been shown to be a better predictor of mortality than BMI classification.

## Clinical Use Case
EOSS is used to:
- Determine appropriate treatment intensity for obesity management
- Risk-stratify patients beyond BMI alone
- Guide decisions on behavioral, pharmacological, and surgical interventions
- Inform metabolic surveillance and monitoring strategies
- Assess bariatric surgery candidacy and postoperative risk

## Calculation Steps

### Step 1: Assess Metabolic Domain
Score the obesity-related risk factors:
- **0** – None
- **1** – Subclinical (borderline HTN, impaired fasting glucose, mildly abnormal lipids)
- **2** – Established risk factors requiring medical intervention (HTN, T2DM, sleep apnea, dyslipidemia)
- **3** – Significant end-organ damage (MI, heart failure, diabetic complications, CKD)
- **4** – Severe/end-stage obesity-related conditions

### Step 2: Assess Physical Domain
Score physical symptoms or functional limitations:
- **0** – None
- **1** – Mild (some dyspnea on exertion, occasional aches, fatigue)
- **2** – Moderate (some limitations in daily activity)
- **3** – Significant (unable to work or complete routine activities)
- **4** – Severe (disabling functional limitations)

### Step 3: Assess Psychological Domain
Score psychological symptoms:
- **0** – None
- **1** – Mild (symptoms of well-being impairment without impact to quality of life)
- **2** – Moderate (depression, anxiety, eating disorders; quality of life beginning to be impacted)
- **3** – Significant (major depression, suicidal ideation; quality of life significantly impacted)
- **4** – Severe (disabling psychological symptoms)

### Step 4: Determine Overall EOSS Stage
The overall EOSS stage equals the **highest** score across all three domains.

### Data Sources (EHR Queries)
The script queries the following tables for patient data:
- **diagnostic_record**: Diagnoses (T2DM, HTN, dyslipidemia, sleep apnea, MI, HF, CKD, etc.)
- **examination_report**: Physical exam findings (functional limitations, knee/joint issues, acanthosis nigricans, etc.)
- **laboratory_result**: Lab values (fasting glucose, HbA1c, lipids, GGT, etc.)
- **vital_signs**: Blood pressure, anthropometrics
- **patient_information**: Demographics

## Interpretation

| EOSS Stage | Clinical Meaning | Management |
|---|---|---|
| 0 | No obesity-related risk factors | Identify weight contributors; lifestyle counseling |
| 1 | Subclinical risk factors only | Investigate non-weight contributors; intensive lifestyle interventions; monitor |
| 2 | Established comorbidities | Initiate obesity treatments (behavioral, pharmacological, surgical); closely manage comorbidities |
| 3 | Significant end-organ damage | More intensive obesity treatment; aggressively manage comorbidities |
| 4 | Severe/end-stage conditions | Aggressive obesity management; pain management, OT, psychosocial support |

## How to Run
bash
python "Edmonton Obesity Staging System (EOSS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Sharma AM, Kushner RF. A proposed clinical staging system for obesity. Int J Obes (Lond). 2009;33(3):289-295.
2. Kuk JL, et al. Edmonton Obesity Staging System: association with weight outcomes. Health Rep. 2011;22(3):41-51.
3. Canning KL, et al. Edmonton Obesity Staging System prevalence and association with weight loss. Obes Surg. 2015;25(7):1214-1220.
4. MDCalc: Edmonton Obesity Staging System (EOSS). https://www.mdcalc.com/calc/10536/edmonton-obesity-staging-system-eoss