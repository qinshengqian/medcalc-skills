---
name: Cardiac Output (Fick's Formula)
description: Calculates cardiac output and cardiac index using Fick's principle based on oxygen consumption and arteriovenous oxygen difference.
inputs:
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: hemoglobin
    type: float
    description: Hemoglobin concentration in g/dL
  - name: sao2
    type: float
    description: Arterial oxygen saturation as a percentage (0-100)
  - name: svo2
    type: float
    description: Mixed venous oxygen saturation as a percentage (0-100)
outputs:
  - name: bsa
    type: float
    description: Body surface area in m² (DuBois formula)
  - name: cao2
    type: float
    description: Arterial oxygen content in mL/dL
  - name: cvo2
    type: float
    description: Mixed venous oxygen content in mL/dL
  - name: av_o2_difference
    type: float
    description: Arteriovenous oxygen difference in mL/dL
  - name: vo2
    type: float
    description: Assumed oxygen consumption in mL/min
  - name: cardiac_output
    type: float
    description: Cardiac output in L/min
  - name: cardiac_index
    type: float
    description: Cardiac index in L/min/m²
---

# Cardiac Output (Fick's Formula)

## Description
Calculates cardiac output (CO) and cardiac index (CI) using the Fick principle, which states that total oxygen consumption equals the product of cardiac output and the arteriovenous oxygen difference.

## Clinical Use Case
Used in cardiac catheterization to assess forward flow, particularly in patients with valvular heart disease (e.g., aortic stenosis, mitral regurgitation) where accurate assessment of cardiac output is essential for calculating valve areas and determining disease severity.

## Calculation Steps
1. **BSA (Body Surface Area)**: DuBois formula = 0.007184 × Height(cm)^0.725 × Weight(kg)^0.425
2. **CaO2 (Arterial O₂ content)**: Hb × 1.34 × (SaO2 / 100) — in mL/dL
3. **CvO2 (Venous O₂ content)**: Hb × 1.34 × (SvO2 / 100) — in mL/dL
4. **C(a-v)O2 (AV O₂ difference)**: CaO2 − CvO2 — in mL/dL
5. **VO2 (O₂ consumption)**: BSA × 125 mL/min/m² (assumed resting value)
6. **Cardiac Output**: VO2 / (C(a-v)O2 × 10) — in L/min
7. **Cardiac Index**: CO / BSA — in L/min/m²

## Interpretation
- **Normal Cardiac Output**: 4.0–8.0 L/min
- **Normal Cardiac Index**: 2.5–4.0 L/min/m²
- **CI < 2.2 L/min/m²**: Indicates reduced forward flow (cardiac impairment)
- **CI < 1.8 L/min/m²**: Severe cardiac impairment

## How to Run
bash
python "Cardiac Output (Fick's Formula)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Fick A. Über die Messung des Blutquantums in den Herzventrikeln. Sitzungsber Phys-Med Ges Würzburg. 1870.
- DuBois D, DuBois EF. A formula to estimate the approximate surface area if height and weight be known. Arch Intern Med. 1916;17:863-871.
- Grossman W. Cardiac Catheterization and Angiography. 4th ed. Philadelphia: Lea & Febiger; 1991.