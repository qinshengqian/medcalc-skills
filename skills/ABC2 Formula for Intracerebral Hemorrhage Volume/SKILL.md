---
name: ABC/2 Formula for Intracerebral Hemorrhage Volume
description: Calculates the volume of an intracerebral hemorrhage using the ABC/2 method (also known as the Kothari method) based on CT scan measurements extracted from the EHR.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: hemorrhage_volume_ml
    type: float
    description: Estimated ICH volume in milliliters using the ABC/2 formula
  - name: is_applicable
    type: boolean
    description: Whether the ABC/2 formula is applicable (i.e., ICH is present on CT)
---

# ABC/2 Formula for Intracerebral Hemorrhage Volume

## Description
The ABC/2 formula (also known as the Kothari method or ellipsoid formula) is a widely used bedside method for estimating the volume of an intracerebral hemorrhage (ICH) on non-contrast CT scans. It approximates the hematoma as an ellipsoid, where:

- **A** = Maximum length of the hemorrhage (in cm) on the CT slice with the largest area of hemorrhage
- **B** = Maximum width perpendicular to A (in cm) on the same CT slice
- **C** = Number of CT slices showing hemorrhage × slice thickness (in cm)

**Volume (mL) = (A × B × C) / 2**

## Clinical Use Case
- Rapid estimation of ICH volume to guide clinical decision-making
- Helps classify ICH as small (<30 mL), moderate (30–60 mL), or large (>60 mL)
- Volume is a key predictor of outcome and helps determine surgical candidacy
- Essential for risk stratification using ICH score systems

## Calculation Steps
1. Identify the CT slice with the largest area of hemorrhage
2. Measure A: the maximum longitudinal diameter of the hemorrhage on that slice (cm)
3. Measure B: the maximum transverse diameter perpendicular to A on the same slice (cm)
4. Count the number of CT slices on which the hemorrhage is visible
5. Determine C: number of slices × slice thickness (cm)
6. Calculate Volume = (A × B × C) / 2

## Interpretation
| Volume | Category | Clinical Significance |
|--------|----------|---------------------|
| < 30 mL | Small | Generally better prognosis; medical management usually sufficient |
| 30–60 mL | Moderate | Intermediate risk; consider surgical evaluation based on location |
| > 60 mL | Large | Poor prognosis; surgical evacuation may be considered especially in cerebellar or lobar hemorrhages |

## Important Notes
- The ABC/2 formula is most accurate for regular, ellipsoid-shaped hematomas
- It may overestimate volume for irregular or multi-lobulated hemorrhages (consider ABC/3 for those)
- For hemorrhagic transformation of ischemic stroke (often irregular/multi-lobulated), ABC/3 may be more accurate
- This formula is ONLY applicable when intracerebral hemorrhage is present on CT
- If no hemorrhage is identified on imaging, the ABC/2 formula is not applicable
- The script searches examination_report, diagnostic_record, and admission_record for hemorrhage data
- If hemorrhage is identified but measurements cannot be parsed, manual measurement on CT images is required
- The script checks for negation patterns (e.g., 'no hemorrhage') to avoid false positives

## References
- Kothari RU, Brott T, Broderick JP, et al. The ABCs of measuring intracerebral hemorrhage volumes. Stroke. 1996;27(8):1304-1305.
- Gebel JM, Sila CA, Sloan MA, et al. Comparison of the ABC/2 estimation technique to computer-assisted volumetric analysis of intracerebral and subdural hematomas complicating the GUSTO-1 trial. Stroke. 1998;29(9):1799-1801.

## How to Run
bash
python "ABC2 Formula for Intracerebral Hemorrhage Volume/scripts/main.py" --patient_id <PATIENT_ID>

