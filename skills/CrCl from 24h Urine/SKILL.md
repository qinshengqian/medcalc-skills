---
name: CrCl from 24h Urine
description: Calculate creatinine clearance from 24-hour urine collection data, which provides a measured (rather than estimated) assessment of renal function.
inputs:
  - name: urine_creatinine
    type: float
    description: Urine creatinine concentration in mg/dL from 24h collection
  - name: urine_volume_24h
    type: float
    description: Total urine volume collected over 24 hours in mL
  - name: serum_creatinine
    type: float
    description: Serum creatinine concentration in mg/dL during the collection period
  - name: collection_time_minutes
    type: float
    description: Duration of urine collection in minutes (default 1440 for 24h)
outputs:
  - name: creatinine_clearance
    type: float
    description: Measured creatinine clearance in mL/min
---

# CrCl from 24h Urine

## Description
This calculator determines creatinine clearance (CrCl) using data from a timed (typically 24-hour) urine collection. Unlike estimation equations (e.g., Cockcroft-Gault, MDRD, CKD-EPI), this method provides a **measured** clearance that reflects actual renal excretory function, making it especially valuable when estimation equations may be unreliable.

## Clinical Use Case
- **Validating estimated GFR/CrCl**: Particularly important in patients with unusual body habitus (e.g., obesity, amputees, muscle wasting) where estimation equations may be inaccurate.
- **Medication dosing**: Provides the most reliable measure of renal drug clearance when precise dosing is critical.
- **Assessing residual kidney function**: Quantifies remaining native kidney function during acute kidney injury or chronic kidney disease progression.
- **Dialysis planning**: Helps determine proximity to dialysis threshold and informs prognosis discussions.
- **Detecting collection errors**: A 24h urine creatinine excretion that is unexpectedly low or high may indicate incomplete or over-collection.

## Calculation Steps
1. Obtain the urine creatinine concentration (U_cr) in mg/dL from the 24-hour collection.
2. Obtain the total urine volume (V) collected over the collection period in mL.
3. Obtain the serum creatinine (S_cr) in mg/dL drawn during the collection period.
4. Confirm the collection time (T); for a standard 24-hour collection, T = 1440 minutes.
5. Calculate CrCl using the formula:
   **CrCl (mL/min) = (U_cr × V) / (S_cr × T)**
6. Optionally, calculate 24h creatinine excretion to assess collection adequacy:
   **CrCl_excreted (mg/24h) = U_cr (mg/dL) × V (mL) / 100**
   Expected: 15-25 mg/kg/day for men, 10-20 mg/kg/day for women.

## Interpretation
| CrCl (mL/min) | CKD Stage | Description |
|----------------|-----------|-------------|
| ≥ 90           | Stage 1   | Normal or high (with other evidence of kidney damage) |
| 60–89          | Stage 2   | Mildly decreased |
| 30–59          | Stage 3a  | Mildly to moderately decreased |
| 15–29          | Stage 3b/4| Moderately to severely decreased (Stage 3b: 15-29 is actually Stage 4) |
| < 15           | Stage 5   | Kidney failure |

**Note on CKD Staging**: The measured CrCl approximates GFR for staging purposes. Stage 3b is 30-44 mL/min and Stage 4 is 15-29 mL/min.

### Clinical Implications
- **CrCl < 30 mL/min**: Significant dose adjustments required for renally cleared medications; avoid nephrotoxic agents.
- **CrCl < 25 mL/min**: Approach to dialysis territory; urgent nephrology involvement recommended.
- **CrCl < 15 mL/min**: Dialysis initiation should be considered based on clinical context.

## References
1. National Kidney Foundation. KDOQI Clinical Practice Guidelines for Chronic Kidney Disease. Am J Kidney Dis. 2002;39(2 Suppl 1):S1-266.
2. Levey AS, et al. GFR estimation: from physiology to public health. Am J Kidney Dis. 2014;63(5):820-834.
3. Kidney Disease: Improving Global Outcomes (KDIGO) CKD Work Group. KDIGO 2012 Clinical Practice Guideline for the Evaluation and Management of Chronic Kidney Disease. Kidney Int Suppl. 2013;3:1-150.

## How to Run
bash
python CrCl\ from\ 24h\ Urine/scripts/main.py --patient_id <PATIENT_ID>
