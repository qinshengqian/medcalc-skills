---
name: ABC/2 Formula for Intracerebral Hemorrhage Volume
description: Estimates the volume of an intracerebral hemorrhage (ICH) on non-contrast CT using the ABC/2 method (also known as the Kothari formula or ellipsoid method).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: hemorrhage_present
    type: boolean
    description: Whether intracerebral hemorrhage is identified on CT
  - name: A
    type: float
    description: Maximum length (longest diameter) of the hematoma in cm
  - name: B
    type: float
    description: Maximum width perpendicular to A on the same CT slice in cm
  - name: C
    type: float
    description: Total depth of hematoma calculated as number of CT slices with hemorrhage multiplied by slice thickness in cm
  - name: volume_ml
    type: float
    description: Estimated hematoma volume in mL calculated as (A × B × C) / 2
  - name: volume_category
    type: string
    description: Categorization of ICH volume - Small (<30 mL), Moderate (30-60 mL), or Large (>60 mL)
---

# ABC/2 Formula for Intracerebral Hemorrhage Volume

## Description
The ABC/2 formula (also known as the Kothari formula) is a validated, rapid bedside method for estimating the volume of an intracerebral hemorrhage (ICH) on non-contrast CT of the brain. It approximates the hematoma as an ellipsoid, where volume = (A × B × C) / 2.

## Clinical Use Case
- Used in the Emergency Department and Neurology/Neurosurgery to rapidly estimate ICH volume from non-contrast CT
- Critical for treatment decisions: volumes >30 mL are associated with higher mortality and may warrant surgical intervention
- Helps guide thrombolysis eligibility assessment (ICH must be ruled out before tPA)
- Used for serial monitoring of hematoma expansion
- Integral component of ICH scoring systems (e.g., ICH Score for mortality prediction)

## Calculation Steps
1. **Identify the CT scan**: Obtain the non-contrast CT head examination report from the EHR
2. **Confirm hemorrhage presence**: Review the radiology report for evidence of intracerebral hemorrhage
3. **Measure A**: Find the largest diameter of the hematoma on a single CT slice (in cm)
4. **Measure B**: Find the diameter perpendicular to A on the same CT slice (in cm)
5. **Calculate C**: Count the number of CT slices where the hematoma is visible and multiply by the slice thickness (in cm); typical slice thickness is 0.5 cm (5 mm)
6. **Apply formula**: Volume (mL) = (A × B × C) / 2
7. **Categorize volume**: Small (<30 mL), Moderate (30–60 mL), Large (>60 mL)

## Interpretation
| Volume Category | Volume Range | Clinical Significance |
|----------------|--------------|----------------------|
| Small | < 30 mL | Lower risk of mortality; generally managed medically |
| Moderate | 30–60 mL | Intermediate risk; close monitoring for expansion |
| Large | > 60 mL | High mortality risk; surgical evacuation may be considered |

**Important**: If no intracerebral hemorrhage is identified on CT, the ABC/2 formula is not applicable. This is a critical finding in acute stroke evaluation as it distinguishes ischemic from hemorrhagic stroke.

## References
- Kothari RU, Brott T, Broderick JP, et al. The ABCs of measuring intracerebral hemorrhage volumes. Stroke. 1996;27(8):1304-1305.
- Hemphill JC III, Bonovich DC, Besmertis L, et al. The ICH score: a simple, reliable grading scale for intracerebral hemorrhage. Stroke. 2001;32(4):891-897.

## How to Run
bash
python "ABC/2 Formula for Intracerebral Hemorrhage Volume/scripts/main.py" --patient_id <PATIENT_ID>
