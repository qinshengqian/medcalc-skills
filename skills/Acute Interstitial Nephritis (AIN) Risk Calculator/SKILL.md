---
name: Acute Interstitial Nephritis (AIN) Risk Calculator
description: Identifies the likelihood of acute interstitial nephritis in at-risk patients being considered for kidney biopsy.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: bun
    type: float
    description: Blood urea nitrogen in mg/dL
  - name: urine_specific_gravity
    type: float
    description: Urine specific gravity from dipstick urinalysis
  - name: urine_protein_dipstick
    type: string
    description: Urine dipstick protein result (e.g., Negative, trace, 1+, 2+, 3+, 4+)
  - name: local_prevalence
    type: float
    description: Local prevalence of AIN among all biopsies (default 0.23 if unknown)
  - name: probability
    type: string
    description: Qualitative probability of AIN (Low, Intermediate, High)
---

# Acute Interstitial Nephritis (AIN) Risk Calculator

## Description
The AIN Risk Calculator identifies the likelihood of acute interstitial nephritis in at-risk patients for whom a kidney biopsy is being considered. It was developed and validated by Moledina et al. using electronic health record variables.

## Clinical Use Case
This calculator should be used for patients with acute kidney injury where AIN is in the differential diagnosis and a kidney biopsy is being considered. It helps stratify probability of AIN to guide decision-making about biopsy.

## Calculation Steps
1. Query the EHR database for serum creatinine, BUN, urine specific gravity, and urine dipstick protein results.
2. Assess key predictors:
   - Urine dipstick protein ≥2+ increases AIN likelihood
   - Low urine specific gravity (<1.010) suggests tubular dysfunction and increases AIN likelihood
   - Elevated BUN and creatinine confirm AKI but are less discriminating
3. Determine qualitative probability:
   - **Low probability**: Protein ≤1+ AND specific gravity ≥1.010
   - **Intermediate to High probability**: Protein ≥2+ OR specific gravity <1.010
4. Apply local prevalence adjustment if available (default 0.23).

## Interpretation
- **Low probability**: AIN is unlikely; evaluate for alternative diagnoses (e.g., prerenal azotemia, ATN).
- **Intermediate or High probability**: AIN is possible; further evaluation with kidney biopsy is warranted.

Note: This tool should not be the sole determinant for pursuing a biopsy. Clinical judgment including medication exposure, rash, eosinophilia, and fever remains crucial.

## References
- Moledina DG, et al. Development and external validation of a diagnostic model for acute interstitial nephritis. CJASN. 2022.
- MD Calc: https://www.mdcalc.com/calc/10550/acute-interstitial-nephritis-ain-risk-calculator

## How to Run
bash
python "Acute Interstitial Nephritis (AIN) Risk Calculator/scripts/main.py" --patient_id <PATIENT_ID>
