---
name: Acute Decompensated Heart Failure National Registry (ADHERE) Algorithm
description: Predicts in-hospital mortality in patients with acute decompensated heart failure using admission BUN and systolic blood pressure.
inputs:
  - name: BUN
    type: float
    description: Blood Urea Nitrogen on admission (mg/dL)
  - name: systolic_blood_pressure
    type: float
    description: Systolic blood pressure on admission (mmHg)
outputs:
  - name: risk_category
    type: string
    description: Mortality risk category (Low, Intermediate, or High)
  - name: mortality_range
    type: string
    description: Estimated in-hospital mortality rate range
---

# Acute Decompensated Heart Failure National Registry (ADHERE) Algorithm

## Description
The ADHERE Algorithm is a Classification and Regression Tree (CART)-based decision tool derived from the ADHERE registry of over 100,000 heart failure hospitalizations. It uses two simple admission variables—BUN and systolic blood pressure—to stratify patients into low, intermediate, or high in-hospital mortality risk categories.

## Clinical Use Case
This calculator is used at the time of admission for acute decompensated heart failure (ADHF) to:
- Estimate in-hospital mortality risk
- Guide level of care decisions (ICU vs. telemetry ward)
- Inform the urgency of cardiology consultation
- Help allocate monitoring resources appropriately

## Calculation Steps
The ADHERE Algorithm uses a binary decision tree:

1. **First node**: Is BUN ≥ 43 mg/dL?
   - **Yes**: Proceed to check systolic blood pressure
     - Is SBP < 115 mmHg?
       - **Yes**: **High Mortality Risk** (in-hospital mortality ~10.1–10.3%)
       - **No**: **Intermediate Mortality Risk** (in-hospital mortality ~5.1–5.3%)
   - **No**: Proceed to check systolic blood pressure
     - Is SBP < 115 mmHg?
       - **Yes**: **Intermediate Mortality Risk** (in-hospital mortality ~2.1–2.3%)
       - **No**: **Low Mortality Risk** (in-hospital mortality <1%)

### BUN Estimation Fallback
If BUN is not directly available in the laboratory results, the calculator estimates BUN from creatinine using a BUN/Creatinine ratio of 15:1 (conservative estimate typical for ADHF patients). This estimation is clearly flagged in the output. When a measured BUN becomes available, it should be used preferentially.

## Interpretation
- **Low Risk** (<1% mortality): Patients may be safely managed on a general telemetry ward with standard heart failure protocols.
- **Intermediate Risk** (2.1–5.3% mortality): Patients warrant close monitoring; cardiology consultation is advisable. The specific mortality range depends on the pathway (BUN-driven vs. SBP-driven intermediate risk).
- **High Risk** (10.1–10.3% mortality): Patients should be considered for ICU-level care with intensive hemodynamic monitoring, early cardiology involvement, and aggressive therapy optimization.

## How to Run
bash
python ADHERE\ Algorithm/scripts/main.py --patient_id <PATIENT_ID>


## References
- Fonarow GC, et al. Risk stratification for in-hospital mortality in acutely decompensated heart failure: classification and regression tree analysis. JAMA. 2005;293(5):572-580.
- ADHERE Scientific Advisory Committee. The Acute Decompensated Heart Failure National Registry (ADHERE): contemporary observations on characteristics and outcomes. Rev Cardiovasc Med. 2003;4(suppl 7):S21-S30.