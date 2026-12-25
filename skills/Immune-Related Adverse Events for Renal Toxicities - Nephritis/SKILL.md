---
name: Immune-Related Adverse Events for Renal Toxicities - Nephritis
description: Grades severity of immune-related nephritis secondary to immune checkpoint inhibitor or immune effector cell therapy using CTCAE v5.0 criteria as adapted by ASCO/NCCN guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: grade
    type: integer
    description: CTCAE grade of immune-related nephritis (0, 1, 2, 3, or 4)
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for Renal Toxicities - Nephritis

## Description
This calculator grades the severity of nephritis (acute kidney injury) secondary to immune checkpoint inhibitor (ICPi) or immune effector cell therapy based on CTCAE v5.0 criteria as adapted by ASCO guidelines (Brahmer 2018) and NCCN guidelines. It uses serum creatinine levels compared to both the upper limit of normal (ULN) and the patient's documented baseline creatinine, along with clinical parameters such as need for dialysis, to determine the appropriate grade.

## Clinical Use Case
Use in adult patients who develop elevated creatinine or acute kidney injury while on treatment with immune checkpoint inhibitors (anti-PD-1, anti-PD-L1, anti-CTLA-4) or after immune effector cell therapy (CAR T-cell therapy). This helps guide management decisions regarding immunotherapy continuation, steroid dosing, need for nephrology consult, and consideration of additional immunosuppression.

## Calculation Steps

### Step 1: Retrieve Serum Creatinine and Baseline
- Query the most recent laboratory results for serum creatinine.
- Identify the upper limit of normal (ULN) from the reference range.
- Determine the patient's baseline creatinine from prior records or documented baseline.
- Calculate the ratio of current creatinine to ULN and to baseline.

### Step 2: Apply CTCAE v5.0 / ASCO Grading for Immune-Related Nephritis

#### CTCAE v5.0 Acute Kidney Injury (Baseline-based) Grading:
- **Grade 1**: Creatinine increase of >0.3 mg/dL; OR creatinine 1.5-2.0× above baseline
- **Grade 2**: Creatinine 2.0-3.0× above baseline
- **Grade 3**: Creatinine >3.0× above baseline; OR >4.0 mg/dL; OR initiation of dialysis
- **Grade 4**: Life-threatening consequences; urgent intervention indicated
- **Grade 5**: Death

#### ASCO/NCCN ULN-based Grading for Immune-Related Nephritis:
- **Grade 1**: Creatinine >ULN to 1.5× ULN
- **Grade 2**: Creatinine >1.5× to 3.0× ULN
- **Grade 3**: Creatinine >3.0× to 6.0× ULN
- **Grade 4**: Creatinine >6.0× ULN

### Step 3: Determine Overall Grade
- When both baseline and ULN ratios are available, use the higher grade.
- When only one method is available, use that method's grade.
- The baseline-based CTCAE AKI criteria are preferred when a reliable baseline is documented.

### Step 4: Override Rules
- If dialysis is initiated → minimum Grade 3
- If life-threatening consequences (e.g., urgent dialysis, refractory electrolyte abnormalities) → Grade 4

## Interpretation

| Grade | Description | Management |
|-------|-------------|------------|
| Grade 0 | Creatinine within normal limits | No intervention required for renal toxicity |
| Grade 1 | Creatinine >ULN to 1.5× ULN or 1.5-2.0× baseline | Continue immunotherapy with close monitoring of creatinine every 1-2 weeks; rule out other etiologies (dehydration, medications, obstruction); urinalysis and urine studies |
| Grade 2 | Creatinine >1.5-3.0× ULN or 2.0-3.0× baseline | Hold immunotherapy; start prednisone 0.5-1 mg/kg/day; nephrology consult; urinalysis with sediment, urine protein/creatinine ratio; resume ICPi when creatinine returns to ≤Grade 1 and steroids tapered to ≤10 mg/day prednisone equivalent |
| Grade 3 | Creatinine >3.0-6.0× ULN or >3.0× baseline or >4.0 mg/dL | Hold immunotherapy; IV methylprednisolone 1-2 mg/kg/day; nephrology consult; consider renal biopsy; if no improvement in 48-72h, add mycophenolate mofetil or tacrolimus; permanent discontinuation if recurrent; consider dialysis |
| Grade 4 | Creatinine >6.0× ULN or life-threatening | Permanently discontinue immunotherapy; IV methylprednisolone 2 mg/kg/day; add mycophenolate mofetil; ICU-level care; dialysis as needed; renal transplant evaluation if indicated |

## Important Considerations
- Immune-related nephritis can co-occur with other immune-related adverse events (colitis, pneumonitis, hepatitis, etc.).
- Pre-renal azotemia (dehydration, hypotension), obstructive nephropathy, nephrotoxic medications, and tumor lysis syndrome must be ruled out.
- Anti-PD-1/PD-L1 agents carry higher nephrotoxicity risk than anti-CTLA-4 agents; combination therapy has the highest risk.
- Onset is typically 3-10 months after ICPi initiation but can occur at any time.
- Urinalysis showing sterile pyuria, white cell casts, or proteinuria supports immune-mediated nephritis.
- Renal biopsy is the gold standard for diagnosis (typically shows acute interstitial nephritis).
- Monitor for electrolyte abnormalities (hyperkalemia, hyperphosphatemia) and volume overload.
- Infliximab should be avoided in hepatitis (can cause hepatotoxicity); mycophenolate mofetil is preferred for steroid-refractory nephritis.

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Blockade Therapy: ASCO Guideline. J Clin Oncol. 2018;36(17):1714-1768.
- Schneider BJ, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Inhibitor Therapy: NCCN Guidelines. J Natl Compr Canc Netw. 2023.
- CTCAE v5.0, National Cancer Institute.
- Haanen JBAG, et al. Management of toxicities from immunotherapy: ESMO Clinical Practice Guidelines. Ann Oncol. 2017;28(suppl_4):iv119-iv142.
- Cortazar FB, et al. Clinicopathological features of acute kidney injury associated with immune checkpoint inhibitors. Kidney Int. 2016;90(3):638-647.

## How to Run
bash
python "Immune-Related Adverse Events for Renal Toxicities - Nephritis/scripts/main.py" --patient_id <PATIENT_ID>