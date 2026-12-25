---
name: MELDNa/MELD-Na Score for Liver Cirrhosis
description: Calculates the Model for End-Stage Liver Disease with Sodium (MELD-Na) score to assess mortality risk in patients with end-stage liver disease, incorporating bilirubin, INR, creatinine, and sodium.
inputs:
  - name: bilirubin
    type: float
    description: Total bilirubin in mg/dL (minimum floor of 1.0)
  - name: inr
    type: float
    description: International Normalized Ratio (minimum floor of 1.0)
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL (minimum floor of 0.8, maximum cap of 4.0)
  - name: sodium
    type: float
    description: Serum sodium in mEq/L (bounded between 125 and 137 for calculation)
outputs:
  - name: meld_score
    type: float
    description: The raw MELD score before sodium adjustment
  - name: meld_na_score
    type: integer
    description: The final MELD-Na score (capped at 40), which determines transplant priority
---

# MELDNa/MELD-Na Score for Liver Cirrhosis

## Description
The MELD-Na score is a modification of the original MELD score that incorporates serum sodium as an additional predictor of mortality in patients with end-stage liver disease. It is the current standard used by UNOS/OPTN for liver transplant allocation in the United States.

## Clinical Use Case
- Assessing severity of chronic liver disease and short-term mortality risk
- Prioritizing patients for liver transplantation
- Guiding goals-of-care discussions in decompensated cirrhosis
- Evaluating prognosis in acute-on-chronic liver failure (ACLF)

## Calculation Steps

### Step 1: Apply Variable Bounds
- Creatinine: floor at 0.8, cap at 4.0 (use 4.0 if on dialysis)
- Bilirubin: floor at 1.0
- INR: floor at 1.0

### Step 2: Calculate MELD Score

MELD = 9.57 × ln(Creatinine) + 3.78 × ln(Bilirubin) + 11.20 × ln(INR) + 6.43

Round to nearest integer.

### Step 3: Calculate MELD-Na
- If MELD < 12: MELD-Na = MELD (no sodium adjustment)
- If MELD ≥ 12:

MELD-Na = MELD + 1.32 × (137 - Na) - 0.033 × MELD × (137 - Na)

Where Na is bounded between 125 and 137.

### Step 4: Apply Cap
MELD-Na is capped at a maximum of 40.

## Interpretation
| MELD-Na Score | 90-Day Mortality Risk | Clinical Significance |
|---------------|----------------------|----------------------|
| < 15 | < 5% | Lower risk, may not need transplant soon |
| 15-19 | ~6-10% | Moderate risk, transplant evaluation indicated |
| 20-29 | ~10-30% | High risk, active transplant listing |
| 30-39 | ~30-50% | Very high risk, high transplant priority |
| ≥ 40 | > 50% | Extremely high risk, highest transplant priority |

## How to Run
bash
python MELDNa-MELD-Na\ Score\ for\ Liver\ Cirrhosis/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Kamath PS, et al. A model to predict survival in patients with end-stage liver disease. Hepatology. 2001;33(2):464-470.
2. Biggins SW, et al. Evidence-based incorporation of serum sodium concentration into MELD. Gastroenterology. 2006;130(6):1652-1660.
3. OPTN/UNOS Policy: MELD-Na allocation.
