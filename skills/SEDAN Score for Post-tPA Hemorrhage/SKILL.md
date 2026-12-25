---
name: SEDAN Score for Post-tPA Hemorrhage
description: Predicts risk of symptomatic intracerebral hemorrhage (sICH) after intravenous thrombolysis (tPA) for acute ischemic stroke.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: sedan_score
    type: integer
    description: Total SEDAN score (0-6), with higher scores indicating greater risk of post-tPA symptomatic intracerebral hemorrhage.
  - name: sICH_risk
    type: string
    description: Estimated risk of symptomatic intracerebral hemorrhage based on the total score.
---

# SEDAN Score for Post-tPA Hemorrhage

## Description
The SEDAN score is a validated prognostic tool that predicts the risk of symptomatic intracerebral hemorrhage (sICH) after intravenous thrombolysis for acute ischemic stroke. It uses readily available clinical and radiographic data obtainable at the time of initial presentation before tPA administration.

## Clinical Use Case
This calculator should be used for patients with acute ischemic stroke who are receiving or being considered for intravenous tPA within 4.5 hours of symptom onset. It does NOT apply to patients receiving only endovascular treatment. It helps clinicians stratify hemorrhagic risk to guide monitoring intensity and inform shared decision-making with patients and families.

## Calculation Steps
The SEDAN score ranges from 0 to 6 points and is calculated as follows:

1. **Blood Sugar (glucose)** on admission:
   - <145 mg/dL (<8.1 mmol/L) → 0 points
   - 145–216 mg/dL (8.1–12.0 mmol/L) → +1 point
   - >216 mg/dL (>12.0 mmol/L) → +2 points

2. **Early infarct signs on initial CT**:
   - No → 0 points
   - Yes (hypoattenuation comprising <1/3 of MCA territory; obscuration of lentiform nucleus or Sylvian fissure; loss of basal ganglion outline or insular ribbon; cortical sulcal effacement) → +1 point

3. **Hyperdense cerebral artery sign on initial CT**:
   - No → 0 points
   - Yes → +1 point

4. **Age > 75 years**:
   - No → 0 points
   - Yes → +1 point

5. **NIH Stroke Scale (NIHSS) ≥ 10**:
   - No → 0 points
   - Yes → +1 point

## Interpretation
| Score | sICH Risk (ECASS-II definition) |
|-------|----------------------------------|
| 0     | ~1.6%                           |
| 1     | ~3-4%                           |
| 2     | ~6-8%                           |
| 3     | ~12-14%                         |
| 4     | ~20-25%                         |
| 5-6   | ~30-40%+                        |

Higher scores indicate progressively greater risk of symptomatic intracerebral hemorrhage. Patients with elevated scores warrant more intensive neurologic monitoring in an ICU setting and a lower threshold for early follow-up imaging.

## How to Run
Execute the following command to calculate the SEDAN score for a specific patient:

bash
python "SEDAN Score for Post-tPA Hemorrhage/scripts/main.py" --patient_id <PATIENT_ID>

If the NIHSS score has already been calculated externally (e.g., from a prior NIHSS assessment), you can provide it directly to avoid estimation errors:

bash
python "SEDAN Score for Post-tPA Hemorrhage/scripts/main.py" --patient_id <PATIENT_ID> --nihss <NIHSS_SCORE>

Examples:
bash
python "SEDAN Score for Post-tPA Hemorrhage/scripts/main.py" --patient_id P000039_06fa8fd9
python "SEDAN Score for Post-tPA Hemorrhage/scripts/main.py" --patient_id P000039_06fa8fd9 --nihss 12


## References
- Strbian D, et al. Symptomatic intracranial hemorrhage after stroke thrombolysis: the SEDAN score. Ann Neurol. 2012;71(5):634-641.
- Mazya MV, et al. External validation of the SEDAN score for prediction of symptomatic intracerebral hemorrhage in stroke thrombolysis. Stroke. 2013;44(6):1595-1600.
- Schrock JW, et al. Validation of the SEDAN score to predict risk of symptomatic intracerebral hemorrhage after IV tPA. Ann Emerg Med. 2014;63(5):583-588.