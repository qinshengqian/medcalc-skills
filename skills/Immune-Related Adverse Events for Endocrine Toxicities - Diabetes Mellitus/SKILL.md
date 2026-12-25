---
name: Immune-Related Adverse Events for Endocrine Toxicities - Diabetes Mellitus
description: Grades severity of hyperglycemia secondary to immune checkpoint inhibitor therapy using CTCAE criteria.
inputs:
  - name: fasting_glucose_mg_dL
    type: float
    description: Fasting blood glucose in mg/dL
  - name: ketosis_present
    type: boolean
    description: Whether ketosis is present (urine ketones positive or anion gap elevated)
  - name: t1dm_evidence
    type: boolean
    description: Whether there is laboratory evidence of type 1 diabetes mellitus (positive GAD65, anti-islet cell, or anti-insulin antibodies; or low C-peptide)
  - name: symptom_severity
    type: string
    description: Severity of symptoms - 'asymptomatic/mild', 'moderate', or 'severe'
  - name: unable_to_perform_adls
    type: boolean
    description: Whether the patient is unable to perform activities of daily living
outputs:
  - name: grade
    type: integer
    description: CTCAE grade (1-4) for immune-related diabetes mellitus
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for Endocrine Toxicities - Diabetes Mellitus

## Description
Grades severity of hyperglycemia secondary to immune checkpoint inhibitor therapy based on CTCAE v5 criteria, as adapted for immune-related adverse events.

## Clinical Use Case
Use in adult patients with signs and symptoms of new or worsening hyperglycemia that developed while on treatment with immune checkpoint inhibitors. This calculator helps determine the severity of immune-related diabetes mellitus to guide management decisions including immunotherapy continuation, insulin initiation, and specialist consultation.

## Calculation Steps
1. Obtain fasting glucose value in mg/dL.
2. Assess for ketosis (urine ketones, anion gap).
3. Evaluate for type 1 diabetes mellitus evidence (GAD65 antibodies, anti-islet cell antibodies, anti-insulin antibodies, C-peptide levels).
4. Determine symptom severity and functional status.
5. Apply grading criteria (CTCAE Hyperglycemia grading adapted for IRAE):
   - **Grade 1**: Asymptomatic or mild symptoms; fasting glucose >ULN to 160 mg/dL (>8.9 mmol/L); no evidence of ketosis or laboratory evidence of T1DM
   - **Grade 2**: Fasting glucose >160-250 mg/dL (>8.9-13.9 mmol/L) regardless of symptoms; OR ketosis or evidence of T1DM at any glucose level
   - **Grade 3**: Fasting glucose >250-500 mg/dL (>13.9-27.8 mmol/L); medically significant, unable to perform ADLs
   - **Grade 4**: Fasting glucose >500 mg/dL (>27.8 mmol/L); life-threatening consequences

## Interpretation
- **Grade 1**: May continue ICPi with close monitoring. Consider oral medications for new-onset T2DM. Screen for T1DM if appropriate.
- **Grade 2**: Hold ICPi until glucose controlled. Consider insulin. Obtain endocrine consultation for T1DM. Admit if ketoacidosis signs present.
- **Grade 3-4**: Hold ICPi until toxicity recovers to grade ≤1. Obtain urgent endocrine consultation. Initiate insulin therapy. Admit if concern for DKA.

## Important Considerations
- Distinguishing T1DM from T2DM is critical. New-onset hyperglycemia without T2DM risk factors should raise concern for T1DM.
- Insulin is the treatment of choice for any patient where the diagnosis is in question.
- Steroid use (e.g., for other immune-related toxicities) can exacerbate hyperglycemia and should be considered in management.

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Inhibitor Therapy: ASCO Guideline Update. J Clin Oncol. 2021.
- CTCAE v5.0, National Cancer Institute.
- MDCalc: Immune-Related Adverse Events for Endocrine Toxicities - Diabetes Mellitus

## How to Run
bash
python "Immune-Related Adverse Events for Endocrine Toxicities - Diabetes Mellitus/scripts/main.py" --patient_id <PATIENT_ID>
