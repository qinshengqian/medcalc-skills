---
name: Mayo Quadratic eGFR
description: Estimates glomerular filtration rate using the Mayo Clinic Quadratic equation, which uses serum creatinine, age, and sex. Performs better than MDRD in patients with preserved renal function and provides a useful cross-check against CKD-EPI estimates.
inputs:
  - name: serum_creatinine
    type: float
    description: Serum creatinine in mg/dL
  - name: age
    type: integer
    description: Patient age in years
  - name: sex
    type: string
    description: Patient sex (Male or Female)
outputs:
  - name: mayo_quadratic_eGFR
    type: float
    description: Estimated glomerular filtration rate in mL/min/1.73 m²
---

# Mayo Quadratic eGFR

## Description
The Mayo Clinic Quadratic equation estimates GFR from serum creatinine, age, and sex. It was developed by Rule et al. (2004) and has shown better performance characteristics than MDRD in patients with preserved renal function. It is particularly useful as a cross-check against CKD-EPI estimates, especially when there is concern about over- or under-estimation by standard equations.

## Clinical Use Case
- Cross-validating eGFR estimates from other equations (CKD-EPI, MDRD)
- Estimating GFR in patients with near-normal or mildly reduced kidney function where MDRD tends to underestimate
- Staging chronic kidney disease when alternative estimates are needed
- Useful in diabetic patients where the equation has shown improved prediction

## Calculation Steps
1. Retrieve serum creatinine (mg/dL), age (years), and sex from patient data
2. If serum creatinine < 0.8 mg/dL, set SCr = 0.8 (floor value per original equation)
3. Apply the Mayo Quadratic formula:
   - GFR = exp(1.911 + 5.249/SCr - 2.114/SCr² - 0.00686 × Age - 0.205 [if Female])
   - For males, the female adjustment factor (0.205) is omitted
4. Report the result in mL/min/1.73 m²

## Interpretation
| eGFR (mL/min/1.73 m²) | CKD Stage | Description |
|------------------------|-----------|-------------|
| ≥ 90 | Stage 1 | Normal or high (with other evidence of kidney damage) |
| 60–89 | Stage 2 | Mildly decreased |
| 45–59 | Stage 3a | Mildly to moderately decreased |
| 30–44 | Stage 3b | Moderately to severely decreased |
| 15–29 | Stage 4 | Severely decreased |
| < 15 | Stage 5 | Kidney failure |

Note: The Mayo Quadratic equation tends to provide higher estimates than MDRD at higher GFR levels and may be more accurate in patients with GFR > 60 mL/min/1.73 m². In patients with significantly reduced GFR (< 30), it generally aligns more closely with other equations.

## How to Run
bash
python "Mayo Quadratic eGFR/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rule AD et al. Using serum creatinine to estimate glomerular filtration rate: accuracy in good health and in chronic kidney disease. Annals of Internal Medicine 2004; 141(12): 929-37.
- Rigalleau V et al. The Mayo Clinic quadratic equation improves the prediction of glomerular filtration rate in diabetic subjects. Nephrology, Dialysis, Transplantation 2007; 22(3): 813-8.
- Saleem M et al. Comparison of the Mayo Clinic Quadratic Equation with the Modification of Diet in Renal Disease equation in a renal outpatient setting. Nephrology 2009; 14(2): 228-32.