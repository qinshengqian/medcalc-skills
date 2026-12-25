---
name: Reducing Vascular Risk in Patients Living with Diabetes
description: Determine which patients with diabetes require vascular protective therapy based on the 2018 Diabetes Canada Clinical Practice Guidelines
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: has_cvd
    type: boolean
    description: Whether the patient has established cardiovascular disease (angina, previous MI, PTCI, CABG, PAD, cerebrovascular disease)
  - name: has_microvascular_disease
    type: boolean
    description: Whether the patient has microvascular disease (retinopathy, nephropathy, neuropathy)
  - name: diabetes_type
    type: string
    description: Type of diabetes (Type 1 or Type 2)
  - name: diabetes_duration_gt_15
    type: boolean
    description: Whether diabetes duration exceeds 15 years
  - name: a1c_above_target
    type: boolean
    description: Whether HbA1c is above target (>7.0%)
  - name: age
    type: integer
    description: Patient age in years
  - name: has_additional_risk_factor
    type: boolean
    description: Whether the patient has at least one additional cardiovascular risk factor (hypertension, dyslipidemia, smoking, obesity, age >50)
  - name: risk_factor_count
    type: integer
    description: Number of major cardiovascular risk factors present
  - name: recommendation
    type: string
    description: Clinical recommendation for vascular protective therapy
---

# Reducing Vascular Risk in Patients Living with Diabetes

## Description
This tool determines which patients with diabetes require vascular protective therapy based on the 2018 Diabetes Canada Clinical Practice Guidelines for the Prevention and Management of Diabetes. Diabetes significantly accelerates the development and natural history of cardiovascular disease compared to individuals without diabetes. Healthy behaviour interventions and pharmacological approaches aimed at cardiovascular disease risk reduction can significantly reduce morbidity and mortality.

## Clinical Use Case
Use this tool when assessing patients with type 2 diabetes to determine whether statin therapy and other vascular-protective pharmacotherapy (e.g., SGLT2 inhibitors, GLP-1 receptor agonists, ACE inhibitors/ARBs) are indicated for cardiovascular risk reduction.

## Calculation Steps
1. **Assess for established cardiovascular disease**: Check for angina, previous MI, previous PTCI, previous CABG, peripheral artery disease (claudication, peripheral bypass), cerebrovascular disease (TIA, CVA)
2. **Assess for microvascular disease**: Check for diabetic retinopathy, nephropathy (albuminuria), neuropathy
3. **Determine diabetes type**: Type 1 or Type 2
4. **Assess diabetes duration**: Whether >15 years
5. **Assess glycemic control**: Whether HbA1c is above target (>7.0%)
6. **Determine age**: Patient age in years
7. **Identify additional risk factors**: Hypertension, dyslipidemia, smoking, obesity (BMI ≥25), age >50 years, CKD, family history of premature CVD
8. **Apply decision logic**:
   - If established CVD → Vascular protective therapy IS indicated
   - If diabetes duration >15 years AND ≥1 additional risk factor → Vascular protective therapy IS indicated
   - If diabetes duration ≤15 years AND ≥2 risk factors (including A1c above target, hypertension, dyslipidemia, age >50, obesity) → Vascular protective therapy IS indicated
   - Otherwise → Focus on lifestyle interventions and risk factor control; reassess periodically

## Interpretation
- **Vascular protective therapy indicated**: Initiate statin therapy (moderate-to-high intensity), consider ACE inhibitor/ARB, and evaluate for SGLT2 inhibitor or GLP-1 receptor agonist based on cardiovascular outcome trial evidence
- **Vascular protective therapy not clearly indicated**: Emphasize healthy behaviour interventions (diet, exercise, smoking cessation, weight management) and optimize glycemic control; reassess risk profile regularly

## References
- Stone JA, Houlden RL, Lin P, Udell JA, Verma S. Cardiovascular Protection in People With Diabetes. Canadian Journal of Diabetes 2018, 42 Suppl 1: S162-S169
- Diabetes Canada Clinical Practice Guidelines Expert Committee. Diabetes Canada 2018 Clinical Practice Guidelines for the Prevention and Management of Diabetes in Canada. Can J Diabetes 2018;42(Suppl 1):S1-S325

## How to Run
Run the skill script with the patient ID:
bash
python "Reducing Vascular Risk in Patients Living with Diabetes/scripts/main.py" --patient_id <PATIENT_ID>
