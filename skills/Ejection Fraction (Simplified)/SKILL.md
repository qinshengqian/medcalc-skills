---
name: Ejection Fraction (Simplified)
description: Calculates left ventricular ejection fraction using the Teichholz method from LV dimensions (LVEDD, LVESD) obtained from echocardiography, and classifies heart failure phenotype (HFrEF, HFmrEF, HFpEF).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve echocardiogram data from the EHR
outputs:
  - name: lvedd_mm
    type: float
    description: Left ventricular end-diastolic dimension in mm
  - name: lvesd_mm
    type: float
    description: Left ventricular end-systolic dimension in mm
  - name: lvedv_ml
    type: float
    description: Left ventricular end-diastolic volume in mL (Teichholz method)
  - name: lvesv_ml
    type: float
    description: Left ventricular end-systolic volume in mL (Teichholz method)
  - name: ef_percent
    type: float
    description: Calculated ejection fraction percentage (Teichholz method)
  - name: hf_phenotype
    type: string
    description: Heart failure phenotype classification (HFrEF, HFmrEF, HFpEF)
---

# Ejection Fraction (Simplified)

## Description
Calculates left ventricular ejection fraction (LVEF) using the **Teichholz method**, a simplified M-mode/2D echocardiographic approach that estimates LV volumes from linear dimensions (LVEDD and LVESD). Also classifies heart failure into phenotypes based on the calculated EF.

## Clinical Use Case
Used when echocardiographic linear dimensions (LVEDD, LVESD) are available to:
- Quantify LV systolic function via EF
- Classify heart failure phenotype to guide evidence-based management
- Assess cardiac structural remodeling

## Calculation Steps
1. Retrieve LVEDD and LVESD (in mm) from the most recent echocardiogram report
2. Convert dimensions to cm
3. Calculate LV volumes using the Teichholz formula:
   - LVEDV = 7 × LVEDD³ / (2.4 + LVEDD)
   - LVESV = 7 × LVESD³ / (2.4 + LVESD)
4. Calculate EF = (LVEDV - LVESV) / LVEDV × 100%
5. Classify HF phenotype:
   - EF ≤ 40% → HFrEF (Heart Failure with Reduced Ejection Fraction)
   - EF 41–49% → HFmrEF (Heart Failure with Mildly Reduced Ejection Fraction)
   - EF ≥ 50% → HFpEF (Heart Failure with Preserved Ejection Fraction)

## Interpretation
- **HFrEF (EF ≤ 40%)**: Systolic dysfunction; dilated LV; guideline-directed medical therapy (GDMT) with ACEi/ARNI, beta-blocker, MRA, SGLT2i indicated
- **HFmrEF (EF 41–49%)**: Mildly reduced systolic function; SGLT2i recommended; consider GDMT
- **HFpEF (EF ≥ 50%)**: Preserved systolic function with diastolic dysfunction; SGLT2i recommended; manage comorbidities and filling pressures

## How to Run
bash
python "Ejection Fraction (Simplified)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Teichholz LE, Kreulen T, Herman MV, Gorlin R. Problems in echocardiographic volume determinations. Am J Cardiol. 1976;37(1):7-11.
- ACC/AHA/HFSA Guideline for the Management of Heart Failure (2022)
- ESC Guidelines for the Diagnosis and Treatment of Acute and Chronic Heart Failure (2021)