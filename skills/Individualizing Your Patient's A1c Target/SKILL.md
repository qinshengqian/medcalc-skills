---
name: Individualizing Your Patient's A1c Target
description: Determine a patient-specific A1C target recommendation based on Diabetes Canada 2018 Clinical Practice Guidelines
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: a1c_target_range
    type: string
    description: The recommended individualized A1c target range
  - name: rationale
    type: string
    description: The clinical rationale for the selected A1c target
---

# Individualizing Your Patient's A1c Target

## Description
This calculator determines a patient-specific A1C target recommendation based on the 2018 Diabetes Canada Clinical Practice Guidelines for the Prevention and Management of Diabetes. It evaluates key patient factors including diabetes type, functional status, hypoglycemia risk, comorbidities, and life expectancy to recommend an appropriate individualized glycemic target.

## Clinical Use Case
Use this calculator when managing patients with type 1 or type 2 diabetes to set an appropriate A1c target that balances the benefits of glycemic control against the risks of hypoglycemia and overtreatment. This is particularly important for patients with:
- History of hypoglycemia or hypoglycemia unawareness
- Insulin therapy with variable glucose patterns
- CKD or other comorbidities increasing hypoglycemia risk
- Microvascular complications (CKD, retinopathy, albuminuria)
- Functional dependency
- Limited life expectancy
- Frailty or dementia

## Calculation Steps
1. **Extract patient data** from EHR: demographics, diagnoses, lab results (A1c, eGFR, ACR), medical history, exam findings
2. **Assess diabetes type**: T1DM vs T2DM from diagnosis codes and clinical text
3. **Determine diabetes duration**: Parse from clinical notes (e.g., "10-year T2DM")
4. **Identify comorbidities**: CKD, albuminuria, hypertension, dyslipidemia, retinopathy
5. **Assess hypoglycemia severity** (with negation handling for phrases like "no hypoglycemic symptoms"):
   - Unawareness → highest risk
   - Recurrent severe → high risk
   - Occasional symptomatic → moderate risk
   - None → low risk
6. **Evaluate functional status and life expectancy**
7. **Apply guideline-based target**:
   - End of life → A1c measurement not recommended
   - Recurrent severe hypoglycemia/unawareness → **7.1–8.5%**
   - Limited life expectancy → **7.1–8.5%**
   - Frail/dementia → **7.1–8.5%**
   - Occasional symptomatic hypoglycemia + multiple risk factors (insulin, CKD, long duration) → **7.1–8.5%**
   - Functionally dependent → **7.1–8.0%**
   - T2DM, low hypoglycemia risk, short duration (≤5 years), no insulin → **≤6.5%**
   - T2DM, low hypoglycemia risk, microvascular complications (CKD/albuminuria), no insulin → **≤6.5%**
   - T2DM, low hypoglycemia risk, microvascular complications, on insulin → **≤7.0%** (with note that ≤6.5% could be considered if hypoglycemia remains absent)
   - Most other patients → **≤7.0%**

## Interpretation
- **≤6.5%**: Tighter control for T2DM patients at low hypoglycemia risk, aiming to reduce microvascular complications (CKD, retinopathy)
- **≤7.0%**: Standard target for most patients with diabetes; also recommended for T2DM patients on insulin with microvascular complications, balancing glycemic benefits against hypoglycemia risk
- **7.1–8.0%**: Relaxed target for functionally dependent patients
- **7.1–8.5%**: Relaxed target for patients with severe hypoglycemia risk, limited life expectancy, frailty/dementia, or compounding hypoglycemia risk factors
- **End of life**: Focus on comfort; avoid symptomatic hyperglycemia and any hypoglycemia

## References
- Berard LD, et al. Monitoring Glycemic Control. Canadian Journal of Diabetes 2018, 42 Suppl 1: S47-S53
- Imran SA, et al. Targets for Glycemic Control. Canadian Journal of Diabetes 2018, 42 Suppl 1: S42-S46

## How to Run
bash
python "Individualizing Your Patient's A1c Target/scripts/main.py" --patient_id <PATIENT_ID>
