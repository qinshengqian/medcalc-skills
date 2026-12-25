---
name: MELD Na (UNOS/OPTN)
description: Quantifies end-stage liver disease severity for transplant prioritization using serum sodium in addition to creatinine, bilirubin, and INR.
inputs:
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL (capped at 1.0–4.0)
  - name: bilirubin
    type: float
    description: Total serum bilirubin in mg/dL (capped at 1.0–4.0)
  - name: inr
    type: float
    description: International Normalized Ratio (capped at 1.0–4.0)
  - name: sodium
    type: float
    description: Serum sodium in mEq/L (clamped to 125–148)
  - name: dialysis_in_past_week
    type: boolean
    description: Whether patient received dialysis at least twice or CVVHD for ≥24 hours in the past week
outputs:
  - name: meld_na_score
    type: integer
    description: MELD Na score (range 6–40), with higher scores indicating greater mortality risk
---

# MELD Na (UNOS/OPTN)

## Description
The MELD Na (Model for End-Stage Liver Disease with Sodium) score is used by the United Network for Organ Sharing (UNOS) and Organ Procurement and Transplantation Network (OPTN) to quantify the severity of end-stage liver disease and prioritize patients for liver transplantation. It extends the original MELD score by incorporating serum sodium, which is an important prognostic factor in cirrhosis.

## Clinical Use Case
- Used for liver transplant listing and prioritization in patients aged ≥12 years with chronic liver disease
- Helps estimate 3-month mortality risk
- Applies to patients with cirrhosis and complications such as ascites, hepatic encephalopathy, or hepatorenal syndrome

## Calculation Steps
1. Cap laboratory values:
   - Creatinine: 1.0–4.0 mg/dL (if on dialysis ≥2x/week or CVVHD ≥24h, set to 4.0)
   - Bilirubin: 1.0–4.0 mg/dL
   - INR: 1.0–4.0
   - Sodium: 125–148 mEq/L
2. Calculate MELD Na:
   MELD-Na = 0.378 × ln(Cr) + 1.120 × ln(Bilirubin) + 0.957 × ln(INR) + 1.320 × (137 − Na)/10 + 0.643
3. Multiply by 10 and round to the nearest integer
4. Clamp the final score to 6–40

## Interpretation
| MELD Na Score | 3-Month Mortality Risk |
|---------------|----------------------|
| < 10          | ~1.9%                |
| 10–19         | ~6.0%                |
| 20–29         | ~19.6%               |
| 30–39         | ~52.6%               |
| ≥ 40          | ~71.3%+              |

- Score ≥10: Consider referral to hepatologist or liver transplant center
- Score ≥15: May warrant transplant evaluation
- Score ≥40: Maximum priority; extremely high short-term mortality

## References
- Kim WR, Biggins SW, Kremers WK, et al. Hyponatremia and mortality among patients on the liver-transplant waiting list. N Engl J Med. 2008;359(10):1018-1026.
- OPTN Policy Notice (January 2016): Addition of serum sodium to MELD score calculation.

## How to Run
bash
python "MELD Na (UNOS-OPTN)/scripts/main.py" --patient_id <PATIENT_ID>
