---
name: Brain Metastases Prognostic Index
description: Estimate prognosis in patients with brain metastases using the diagnosis-specific Graded Prognostic Assessment (DS-GPA) for NSCLC, breast cancer, RCC, melanoma, and other tumor types
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: gpa_score
    type: float
    description: The diagnosis-specific GPA score (0.0 to 4.0)
  - name: estimated_median_survival
    type: string
    description: Estimated median survival based on GPA score and tumor type
---

# Brain Metastases Prognostic Index

## Description
The Brain Metastases Prognostic Index, also known as the Graded Prognostic Assessment (GPA), is a diagnosis-specific prognostic tool that estimates survival for patients with brain metastases. The DS-GPA was developed from an analysis of 3940 patients with newly diagnosed brain metastases and provides unique prognostic models based on primary tumor type (NSCLC, SCLC, melanoma, renal cell carcinoma, breast cancer, GI cancer).

## Clinical Use Case
This calculator is used when a patient with brain metastases needs survival prognosis estimation to guide treatment decisions, including whether to pursue aggressive focal therapy (e.g., radiosurgery, surgery) or supportive/palliative measures.

## Calculation Steps

### NSCLC GPA (Sperduto et al., JCO 2012)
Assigns points across four prognostic factors:

1. **Age**:
   - <60 years: 1.0 point
   - ≥60 years: 0.0 points

2. **Karnofsky Performance Status (KPS)**:
   - KPS 90–100: 2.0 points
   - KPS 70–80: 1.0 point
   - KPS 50–60: 0.5 points
   - KPS <50: 0.0 points

3. **Extracranial Metastases**:
   - Absent: 1.0 point
   - Present: 0.0 points

4. **Number of Brain Metastases**:
   - 1 lesion: 1.0 point
   - 2–3 lesions: 0.5 points
   - ≥4 lesions: 0.0 points

**Total NSCLC GPA = Sum of all points (range 0.0–4.0)**

### Breast Cancer GPA (Sperduto et al., JCO 2012)
Assigns points across four prognostic factors:

1. **Karnofsky Performance Status (KPS)**:
   - KPS 90–100: 1.0 point
   - KPS 70–80: 0.5 points
   - KPS <70: 0.0 points

2. **Number of Brain Metastases**:
   - 1 lesion: 1.0 point
   - 2–3 lesions: 0.5 points
   - ≥4 lesions: 0.0 points

3. **Age**:
   - <55 years: 1.0 point
   - ≥55 years: 0.5 points

4. **Extracranial Disease Control**:
   - Controlled (no visceral metastases): 1.0 point
   - Uncontrolled (visceral metastases present): 0.5 points

**Total Breast GPA = Sum of all points (range 0.0–4.0)**

### Renal Cell Carcinoma GPA (Sperduto et al., JCO 2012)
Assigns points across four prognostic factors:

1. **Age**:
   - <60 years: 1.0 point
   - ≥60 years: 0.5 points

2. **Karnofsky Performance Status (KPS)**:
   - KPS 90–100: 1.0 point
   - KPS 70–80: 0.5 points
   - KPS <70: 0.0 points

3. **Number of Brain Metastases**:
   - 1 lesion: 1.0 point
   - 2–3 lesions: 0.5 points
   - ≥4 lesions: 0.0 points

4. **Extracranial Metastases**:
   - Absent: 1.0 point
   - Present: 0.5 points

**Total RCC GPA = Sum of all points (range 0.5–4.0)**

## Interpretation

### RCC GPA Survival Estimates
| GPA Score | Estimated Median Survival |
|-----------|--------------------------|
| 3.5–4.0   | ~14.0 months             |
| 3.0       | ~11.3 months             |
| 2.5       | ~8.8 months              |
| 2.0       | ~6.6 months              |
| 1.5       | ~4.9 months              |
| 1.0       | ~3.4 months              |
| 0.5       | ~2.2 months              |

### NSCLC GPA Survival Estimates
| GPA Score | Estimated Median Survival |
|-----------|--------------------------|
| 3.5–4.0   | ~14.8 months             |
| 3.0       | ~9.7 months              |
| 2.5       | ~7.7 months              |
| 2.0       | ~6.5 months              |
| 1.5       | ~4.9 months              |
| 1.0       | ~3.4 months              |
| 0.5       | ~2.8 months              |
| 0.0       | ~1.1 months              |

### Breast Cancer GPA Survival Estimates
| GPA Score | Estimated Median Survival |
|-----------|--------------------------|
| 3.5–4.0   | ~25 months               |
| 3.0       | ~18 months               |
| 2.5       | ~13 months               |
| 2.0       | ~8 months                |
| 1.5       | ~5 months                |
| 0.0–1.0   | ~3 months                |

A higher GPA score indicates better prognosis. Patients with GPA ≥2.0 are generally considered candidates for more aggressive focal therapies (e.g., stereotactic radiosurgery), while those with lower scores may benefit more from whole-brain radiation or supportive care.

## How to Run
bash
python "Brain Metastases Prognostic Index/scripts/main.py" --patient_id <PATIENT_ID> [--kps <KPS_VALUE>]

Optional arguments:
- `--kps`: Override the KPS value if it has been clinically determined (e.g., 70). If not provided, KPS is inferred from clinical notes in the EHR.


## References
1. Sperduto PW, Kased N, Roberge D, et al. Summary report on the graded prognostic assessment: an accurate and facile diagnosis-specific tool to estimate survival for patients with brain metastases. J Clin Oncol. 2012;30(4):419-425.
2. Sperduto PW, Deegan BJ, Li J, et al. Estimating survival in patients with breast cancer and brain metastases: an updated Breast Graded Prognostic Assessment. J Clin Oncol. 2020;38(13):1404-1413.