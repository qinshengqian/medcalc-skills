---
name: Immune-Related Adverse Events for GI Toxicity - Hepatitis
description: Grades severity of immune-related hepatitis secondary to immune checkpoint inhibitor or immune effector cell therapy using CTCAE v5.0 criteria as adapted by ASCO/NCCN guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: grade
    type: integer
    description: CTCAE grade of immune-related hepatitis (1, 2, 3, or 4)
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for GI Toxicity - Hepatitis

## Description
This calculator grades the severity of hepatitis secondary to immune checkpoint inhibitor (ICPi) or immune effector cell therapy based on CTCAE v5.0 criteria as adapted by ASCO guidelines (Brahmer 2018) and NCCN guidelines. It uses AST and ALT levels (expressed as multiples of the upper limit of normal), total bilirubin, and clinical symptoms to determine the appropriate grade.

## Clinical Use Case
Use in adult patients who develop elevated transaminases while on treatment with immune checkpoint inhibitors (anti-PD-1, anti-PD-L1, anti-CTLA-4) or after immune effector cell therapy (CAR T-cell therapy). This helps guide management decisions regarding immunotherapy continuation, steroid dosing, need for hepatology consult, and consideration of additional immunosuppression (e.g., mycophenolate mofetil).

## Calculation Steps

### Step 1: Retrieve Liver Function Tests
- Query the most recent laboratory results for AST, ALT, and total bilirubin.
- Identify the upper limit of normal (ULN) for each test from the reference range.
- Calculate the ratio of each value to its ULN.

### Step 2: Determine the Highest Transaminase Elevation
- Use the higher of AST or ALT (as a multiple of ULN) for grading.
- Also assess total bilirubin level.

### Step 3: Apply CTCAE/ASCO Grading for Immune-Related Hepatitis
- **Grade 1**: AST/ALT >ULN to 3× ULN; total bilirubin normal or ≤1.5× ULN
- **Grade 2**: AST/ALT >3× to 5× ULN; total bilirubin >1.5× to 3× ULN (if elevated)
- **Grade 3**: AST/ALT >5× to 20× ULN; total bilirubin >3× to 10× ULN (if elevated)
- **Grade 4**: AST/ALT >20× ULN; total bilirubin >10× ULN (if elevated)
- **Grade 5**: Death

### Step 4: Override Rules
- If total bilirubin >3× ULN with any transaminase elevation → minimum Grade 3
- If concurrent symptoms of liver failure (encephalopathy, coagulopathy) → minimum Grade 4
- When transaminase grade and bilirubin grade differ, use the higher grade

## Interpretation

| Grade | Description | Management |
|-------|-------------|------------|
| Grade 1 | AST/ALT >ULN to 3× ULN | Continue ICPi with close monitoring of LFTs every 1-2 weeks; consider workup for other etiologies |
| Grade 2 | AST/ALT >3× to 5× ULN | Hold ICPi; start prednisone 1 mg/kg/day; monitor LFTs every 3-7 days; resume ICPi when AST/ALT ≤Grade 1 and steroids tapered to ≤10 mg/day prednisone equivalent |
| Grade 3 | AST/ALT >5× to 20× ULN | Hold ICPi; IV methylprednisolone 1-2 mg/kg/day; hepatology consult; consider liver biopsy; if no improvement in 48-72h, add mycophenolate mofetil; permanent discontinuation if recurrent |
| Grade 4 | AST/ALT >20× ULN; liver failure | Permanently discontinue ICPi; IV methylprednisolone 2 mg/kg/day; add mycophenolate mofetil; ICU-level care; liver transplant evaluation if indicated |

## Important Considerations
- Immune-related hepatitis can co-occur with other immune-related adverse events (colitis, pneumonitis, etc.).
- Viral hepatitis (HBV, HCV), autoimmune hepatitis, drug-induced liver injury, and hepatic infiltration by tumor must be ruled out.
- Anti-CTLA-4 agents carry higher hepatotoxicity risk than anti-PD-1/PD-L1 agents.
- Combination ICPi therapy (e.g., ipilimumab + nivolumab) has the highest risk.
- Liver biopsy may be needed for Grade 3+ to confirm diagnosis and guide management.
- Mycophenolate mofetil is preferred over infliximab for steroid-refractory hepatitis (infliximab can cause hepatotoxicity).
- Monitor for signs of liver failure: encephalopathy, coagulopathy (elevated INR), rising bilirubin.

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Blockade Therapy: ASCO Guideline. J Clin Oncol. 2018;36(17):1714-1768.
- Schneider BJ, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Inhibitor Therapy: NCCN Guidelines. J Natl Compr Canc Netw. 2023.
- CTCAE v5.0, National Cancer Institute.
- Haanen JBAG, et al. Management of toxicities from immunotherapy: ESMO Clinical Practice Guidelines. Ann Oncol. 2017;28(suppl_4):iv119-iv142.

## How to Run
bash
python "Immune-Related Adverse Events for GI Toxicity - Hepatitis/scripts/main.py" --patient_id <PATIENT_ID>
