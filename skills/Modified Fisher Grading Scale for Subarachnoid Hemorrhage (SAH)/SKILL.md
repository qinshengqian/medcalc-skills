---
name: Modified Fisher Grading Scale for Subarachnoid Hemorrhage (SAH)
description: Grades severity of SAH based on amount and type of subarachnoid blood on CT and presence of intraventricular hemorrhage (IVH), with associated vasospasm risk.
inputs:
  - name: sah_thickness
    type: string
    description: Thickness of subarachnoid hemorrhage on CT - 'none', 'thin' (<1mm), or 'thick' (>=1mm)
  - name: ivh_present
    type: boolean
    description: Whether intraventricular hemorrhage (IVH) is present on CT
outputs:
  - name: modified_fisher_grade
    type: integer
    description: Modified Fisher Grade (0-4) indicating SAH severity and vasospasm risk
---

# Modified Fisher Grading Scale for Subarachnoid Hemorrhage (SAH)

## Description
The Modified Fisher Grading Scale classifies the appearance of subarachnoid hemorrhage on non-contrast head CT and is used to predict the risk of cerebral vasospasm and delayed cerebral ischemia (DCI). It improves upon the original Fisher scale by incorporating intraventricular hemorrhage (IVH) as an independent risk factor.

## Clinical Use Case
This scale is applied to patients with confirmed aneurysmal subarachnoid hemorrhage (aSAH) on initial non-contrast head CT. It helps stratify vasospasm risk and guides neurocritical care planning, including monitoring intensity and prophylactic strategies.

## Calculation Steps
The Modified Fisher Grade is determined by two CT findings:

1. **SAH Thickness**: Assess the depth of subarachnoid blood in the basal cisterns and/or cortical sulci.
   - Thin SAH: < 1 mm in depth
   - Thick SAH: ≥ 1 mm in depth (diffuse or localized)

2. **Intraventricular Hemorrhage (IVH)**: Determine if any blood is present within the ventricular system.

3. **Assign Grade** using the following table:

| Grade | SAH Thickness | IVH Present | Vasospasm Risk |
|-------|---------------|-------------|----------------|
| 0     | No SAH        | No          | Low            |
| 1     | Thin          | No          | Low (~6%)      |
| 2     | Thin          | Yes         | Moderate (~15%)|
| 3     | Thick         | No          | Moderate (~26%)|
| 4     | Thick         | Yes         | High (~40%)    |

## Interpretation
- **Grade 0**: No SAH on CT; vasospasm risk negligible.
- **Grade 1**: Thin SAH without IVH; low vasospasm risk.
- **Grade 2**: Thin SAH with IVH; moderate vasospasm risk; close monitoring warranted.
- **Grade 3**: Thick SAH without IVH; moderate-to-high vasospasm risk; enhanced surveillance.
- **Grade 4**: Thick SAH with IVH; highest vasospasm risk (~40%); aggressive monitoring and prophylaxis (e.g., nimodipine, transcranial Doppler surveillance) indicated.

## Important Notes
- This scale only applies to aneurysmal subarachnoid hemorrhage (aSAH).
- Thin SAH is classified as < 1 mm in depth; thick SAH is ≥ 1 mm in depth.
- The clinician must be able to identify SAH and major neuroanatomical landmarks on head CT.
- Neurological and neurosurgical consultation should be obtained for any SAH on imaging.

## How to Run
bash
python "Modified Fisher Grading Scale for Subarachnoid Hemorrhage (SAH)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Claassen J, Bernardini GL, Kreiter K, et al. Effect of cisternal and ventricular blood on risk of delayed cerebral ischemia after subarachnoid hemorrhage: the Fisher scale revisited. Stroke. 2001;32(9):2012-2020.
- Frontera JA, Claassen J, Schmidt JM, et al. Prediction of symptomatic vasospasm after subarachnoid hemorrhage: the modified Fisher scale. Neurosurgery. 2006;59(1):21-27.