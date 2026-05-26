---
name: C-Peptide to Glucose Ratio
description: Assesses beta cell secretory function in patients with diabetes/prediabetes by calculating the ratio of serum C-peptide to plasma glucose.
inputs:
  - name: c_peptide
    type: float
    description: Serum C-peptide level in ng/mL
  - name: plasma_glucose
    type: float
    description: Concurrent plasma glucose level in mg/dL
outputs:
  - name: cgr
    type: float
    description: C-Peptide to Glucose Ratio (C-peptide ng/mL / Glucose mg/dL × 100)
  - name: interpretation
    type: string
    description: Clinical interpretation of the CGR value
---

# C-Peptide to Glucose Ratio

## Description
The C-Peptide to Glucose Ratio (CGR) assesses β-cell secretory function in patients with diabetes or prediabetes. It contextualizes the C-peptide level by the concurrent glucose level, providing a more accurate assessment of endogenous insulin production than C-peptide alone.

## Clinical Use Case
Used when evaluating a patient with diabetes to determine whether their pancreas is still producing meaningful amounts of insulin. This helps guide treatment decisions—specifically whether a patient might benefit from non-insulin therapies (like GLP-1 receptor agonists) or requires insulin therapy.

## Calculation Steps
1. Obtain a fasting (or random) serum C-peptide level in ng/mL
2. Obtain a concurrent plasma glucose level in mg/dL
3. Calculate CGR = (C-peptide [ng/mL] / Plasma Glucose [mg/dL]) × 100

## Interpretation
| CGR | Interpretation | Suggested Management |
|-----|---------------|---------------------|
| < 2 | Insulin deficiency | Insulin therapy is necessary |
| 2–5 | Impaired insulin secretion | Basal insulin plus other antidiabetic agents |
| > 5 | Preserved insulin secretion | Insulin is usually unnecessary; consider oral agents or GLP-1 RA |

A result < 2 is consistent with type 1 diabetes, while > 5 is more consistent with type 2 diabetes with preserved beta-cell function.

## References
- Saisho Y. Postprandial C-Peptide to Glucose Ratio as a Marker of β Cell Function. PMC4881566. 2016.
- Fritsche A, et al. Considering Insulin Secretory Capacity as Measured by a Fasting C-Peptide/Glucose Ratio. PubMed 32947641. 2022.
- MDCalc: C-Peptide to Glucose Ratio. https://www.mdcalc.com/calc/10529/c-peptide-glucose-ratio

## How to Run
bash
python "C-Peptide to Glucose Ratio/scripts/main.py" --patient_id <PATIENT_ID>
