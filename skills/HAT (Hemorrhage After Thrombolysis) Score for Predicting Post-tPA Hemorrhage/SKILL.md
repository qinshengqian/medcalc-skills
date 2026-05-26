---
name: HAT (Hemorrhage After Thrombolysis) Score for Predicting Post-tPA Hemorrhage
description: Assesses hemorrhage risk after tPA administration by evaluating diabetes/glucose, NIHSS, and CT hypodensity.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: hat_score
    type: integer
    description: Total HAT Score (0-5)
  - name: symptomatic_ich_risk
    type: string
    description: Risk category for symptomatic intracranial hemorrhage
  - name: fatal_ich_risk
    type: string
    description: Risk category for fatal intracranial hemorrhage
---

# HAT (Hemorrhage After Thrombolysis) Score for Predicting Post-tPA Hemorrhage

## Description
The HAT (Hemorrhage After Thrombolysis) Score is a practical, quick, and easy-to-perform scale that allows reasonable risk stratification of intracerebral hemorrhage after intravenous thrombolysis with tPA. It was developed to help clinicians estimate the probability of symptomatic and fatal intracranial hemorrhage following tPA administration.

## Clinical Use Case
This calculator is used in acute ischemic stroke patients who are being considered for or have received intravenous tPA (alteplase). It helps:
- Estimate the risk of symptomatic intracranial hemorrhage (sICH) post-tPA
- Estimate the risk of fatal ICH post-tPA
- Guide informed consent discussions with patients and families
- Determine monitoring intensity in the post-tPA period

## Calculation Steps
The HAT Score consists of three components:

### Component 1: History of Diabetes OR Initial Glucose >200 mg/dL
- No: 0 points
- Yes: +1 point

### Component 2: Pre-tPA NIH Stroke Scale (NIHSS)
- <15: 0 points
- 15-20: +1 point
- ≥20: +2 points

### Component 3: Easily Visible Hypodensity on Initial Head CT
- No: 0 points
- Yes, <1/3 of MCA territory: +1 point
- Yes, ≥1/3 of MCA territory: +2 points

**Total HAT Score = Sum of all components (range 0-5)**

## Interpretation

| HAT Score | Risk of Symptomatic ICH | Risk of Fatal ICH |
|-----------|------------------------|-------------------|
| 0         | ~2%                    | ~0%               |
| 1         | ~4-5%                  | ~1%               |
| 2         | ~8-10%                 | ~2-3%             |
| 3         | ~13-15%                | ~5-6%             |
| 4-5       | ~20-30%+               | ~10%+             |

- Low risk (0-1): Standard monitoring post-tPA
- Moderate risk (2): Enhanced monitoring, more frequent neuro checks
- High risk (3+): Intensive monitoring, consider neuro-ICU, aggressive BP control

## Data Sources from EHR
- **Diabetes history**: diagnostic_record table (diagnosis_name containing 'diabetes')
- **Glucose level**: laboratory_result table (test_item_name containing 'glucose')
- **NIHSS**: examination_report table (search in exam_findings, exam_conclusion, or intact_exam_report for NIHSS documentation)
- **CT hypodensity**: examination_report table (exam_item_name = 'Head CT', review exam_findings and radiology_note for hypodensity description and extent)

## How to Run
bash
python "HAT (Hemorrhage After Thrombolysis) Score for Predicting Post-tPA Hemorrhage/scripts/main.py" --patient_id <PATIENT_ID> [--nihss <NIHSS_VALUE>]

Optional: If the NIHSS has already been calculated but is not documented in the EHR, provide it via the --nihss flag to ensure accurate scoring. Without this flag, the script defaults NIHSS to <15 (0 points) if not found in the EHR, which may underestimate risk.


## References
- Lou M, Safdar A, Mehdiratta M, et al. The HAT Score: a simple grading scale for predicting hemorrhage after thrombolysis. Neurology. 2008;71(18):1417-1423.
- doi: 10.1212/01.wnl.0000330297.94506.9d