---
name: New England Spinal Metastatic Score (NESMS)
description: Prognostic tool for survival in patients with spinal metastases, guiding clinical decision-making regarding surgical vs. non-operative management.
inputs:
  - name: visceral_metastases
    type: boolean
    description: Whether the patient has any visceral (organ) metastases (e.g., lung, liver, adrenal)
  - name: primary_tumor_type
    type: string
    description: Primary tumor type - 'lung', 'breast', 'renal', 'lymphoma', 'myeloma', or 'other'
  - name: single_skeletal_metastasis
    type: boolean
    description: Whether there is only a single skeletal metastasis
  - name: ambulatory_independently
    type: boolean
    description: Whether the patient can ambulate independently at presentation
  - name: albumin_g_dL
    type: float
    description: Serum albumin level in g/dL
outputs:
  - name: nesms_score
    type: integer
    description: Total NESMS score (0-5), with higher scores indicating better prognosis
  - name: prognosis_category
    type: string
    description: Prognostic category based on score (0-2 = poor, 3-5 = favorable)
---

# New England Spinal Metastatic Score (NESMS)

## Description
The New England Spinal Metastatic Score (NESMS) is a validated prognostic tool for predicting survival in patients with spinal metastases. It was developed to guide clinicians in their decision-making regarding operative versus non-operative management and to enable patients to better understand expected outcomes.

Numerous studies have found NESMS to be superior to alternative legacy prognostic scores such as Tokuhashi, Bauer, Tomita, and SINS.

## Clinical Use Case
The NESMS is used when:
- A patient presents with spinal metastases and prognostication is needed to guide treatment decisions
- Determining whether surgical intervention (e.g., spinal stabilization) is justified based on expected survival
- Counseling patients about anticipated outcomes
- Comparing against other prognostic scores (Tokuhashi, Tomita, Bauer) for cross-validation

## Calculation Steps
The NESMS consists of 5 scoring components, each worth 1 point if favorable, for a total score of 0-5:

1. **Visceral metastases**: 1 point if NO visceral metastases present; 0 if present
2. **Primary tumor type** (single combined component, max 1 point):
   - Lung cancer: 0 points
   - Favorable type (breast, renal, lymphoma, myeloma): 1 point
   - Other non-lung: 1 point
3. **Single skeletal metastasis**: 1 point if only one skeletal metastasis; 0 if multiple
4. **Ambulatory independently**: 1 point if patient can ambulate independently; 0 if not
5. **Albumin ≥ 3.5 g/dL**: 1 point if yes; 0 if below 3.5

Total score ranges from 0 to 5.

## Interpretation

| Score | Prognosis | 1-Year Survival Expectation |
|-------|-----------|----------------------------|
| 0 | Very Poor | Near 0% survival at 1 year |
| 1 | Poor | Very low survival at 1 year |
| 2 | Poor | Low survival at 1 year |
| 3 | Intermediate | Moderate survival at 1 year |
| 4 | Favorable | Good survival at 1 year |
| 5 | Very Favorable | High likelihood of >1 year survival |

- **Score 0-2**: Poor prognosis; non-operative management or palliative approaches typically recommended
- **Score 3-5**: Favorable prognosis; surgical intervention may be justified if clinically indicated

## How to Run
bash
python "New England Spinal Metastatic Score (NESMS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Schoenfeld AJ, Ferrone ML, Blucher JA, et al. Prospective comparison of the accuracy of the New England Spinal Metastasis Score (NESMS) to legacy scoring systems in prognosticating outcomes following treatment of spinal metastases. Spine J. 2022;22(1):39-48.
2. Schoenfeld AJ, Le HV, Marjoua Y, et al. Assessing the utility of a clinical prediction score regarding 30-day morbidity and mortality following metastatic spinal surgery: the NESMS. Spine J. 2016;16(4):482-490.
3. Schoenfeld AJ, Ferrone ML, Schwab JH, et al. Prospective validation of a clinical prediction score for survival in patients with spinal metastases: the NESMS. Spine J. 2021;21(1):28-36.