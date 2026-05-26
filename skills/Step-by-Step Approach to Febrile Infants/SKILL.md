---
name: Step-by-Step Approach to Febrile Infants
description: Identifies febrile infants ≤90 days old at low risk of invasive bacterial infections using a sequential clinical decision rule.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: eligibility
    type: string
    description: Whether the infant meets eligibility criteria (age ≤90 days with documented fever ≥38.0°C)
  - name: risk_category
    type: string
    description: Risk stratification result - High Risk, Intermediate Risk, or Low Risk for invasive bacterial infection
  - name: step_results
    type: string
    description: Detailed results at each step of the algorithm
  - name: nlr
    type: float
    description: Neutrophil-to-Lymphocyte Ratio (supplementary inflammatory marker)
  - name: recommendation
    type: string
    description: Clinical management recommendation based on risk category
---

# Step-by-Step Approach to Febrile Infants

## Description
The Step-by-Step Approach is a validated clinical decision rule developed by Mintegi et al. for the management of previously healthy febrile infants ≤90 days old presenting with fever without a source. It sequentially evaluates risk factors to identify infants at low risk of invasive bacterial infections (IBI), potentially allowing safe observation without empiric antibiotics.

## Clinical Use Case
This tool should be used for well-appearing, previously healthy term infants ≤90 days of age who present with fever ≥38.0°C without an identifiable source. It helps clinicians determine whether a full septic workup (blood culture, CSF studies, empiric antibiotics) is required, or whether the infant can be safely observed without invasive testing.

## Calculation Steps

### Eligibility Check
- Age ≤90 days
- Documented fever ≥38.0°C (rectal preferred)
- Previously healthy, term infant

### Step-by-Step Algorithm
1. **Step 1 - Clinical Appearance**: Is the infant ill-appearing (abnormal Pediatric Assessment Triangle)?
   - If YES → **HIGH RISK** → Full sepsis workup + empiric antibiotics
   - If NO → Continue to Step 2

2. **Step 2 - Age**: Is the infant ≤21 days old?
   - If YES → **HIGH RISK** → Full sepsis workup + empiric antibiotics
   - If NO → Continue to Step 3

3. **Step 3 - Leukocyturia**: Is urinalysis positive (≥5 WBC/hpf or positive leukocyte esterase)?
   - If YES → **INTERMEDIATE RISK** → Obtain urine culture, consider empiric antibiotics
   - If NO → Continue to Step 4

4. **Step 4 - Absolute Neutrophil Count (ANC)**: Is ANC ≥10,709 cells/μL?
   - If YES → **INTERMEDIATE RISK** → Further workup indicated
   - If NO → Continue to Step 5

5. **Step 5 - Procalcitonin (PCT)**: Is PCT ≥0.5 ng/mL?
   - If YES → **INTERMEDIATE RISK** → Further workup indicated
   - If NO → Continue to Step 6

6. **Step 6 - C-Reactive Protein (CRP)**: Is CRP ≥20 mg/L?
   - If YES → **INTERMEDIATE RISK** → Further workup indicated
   - If NO → **LOW RISK** → Observation without antibiotics may be appropriate

### Supplementary Marker: Neutrophil-to-Lymphocyte Ratio (NLR)
- NLR = ANC / ALC
- In neonates, NLR >7 suggests possible early-onset sepsis
- Useful when PCT or CRP are unavailable

## Interpretation
- **High Risk**: Full sepsis workup (blood culture, urine culture, CSF studies) + empiric broad-spectrum antibiotics + inpatient admission for 36-48 hours minimum
- **Intermediate Risk**: Consider blood culture, urine culture, +/- CSF studies; consider empiric antibiotics; inpatient observation recommended
- **Low Risk**: Close observation without empiric antibiotics may be appropriate; ensure reliable follow-up; consider discharge with 24-hour recheck

## Important Notes
- No decision rule should trump clinical gestalt; high suspicion warrants full workup regardless of score
- For infants <22 days with fever, always treat as high risk per Step 2
- The algorithm requires fever ≥38.0°C; if no documented fever, the tool cannot be formally applied
- Missing biomarkers (PCT, CRP, UA) limit the algorithm's ability to classify risk accurately

## References
- Mintegi S, et al. Validation of the "Step-by-Step" Approach in the Management of Young Febrile Infants. Pediatrics. 2016;138(2):e20154381.
- Gomez B, et al. Validation of the "Step-by-Step" Approach in the Management of Young Febrile Infants. Pediatrics. 2016;138(2):e20154381.
- Kuppermann N, et al. A Clinical Prediction Rule to Identify Febrile Infants ≤60 Days at Low Risk for Invasive Bacterial Infections. JAMA Pediatr. 2019.

## How to Run
Execute the following command to run the calculator for a specific patient:
bash
python "Step-by-Step Approach to Febrile Infants/scripts/main.py" --patient_id <PATIENT_ID>

Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000880_c2252c76).