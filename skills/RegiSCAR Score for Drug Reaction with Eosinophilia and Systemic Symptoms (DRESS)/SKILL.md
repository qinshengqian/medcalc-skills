---
name: RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)
description: Diagnoses drug reaction with eosinophilia and systemic symptoms (DRESS) using the validated RegiSCAR scoring system.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: regiscar_score
    type: integer
    description: Total RegiSCAR score (ranges from -4 to +9)
  - name: interpretation
    type: string
    description: Classification of DRESS likelihood (No case, Possible, Probable, Definite)
---

# RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)

## Description
The RegiSCAR scoring system is a validated clinical tool used to classify the likelihood of Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS). It integrates clinical features (fever, lymphadenopathy, rash characteristics), laboratory findings (eosinophilia, atypical lymphocytes), histopathology (biopsy), organ involvement, disease course (resolution time), and exclusion of alternative diagnoses.

## Clinical Use Case
This calculator should be used when a patient presents with a drug-related skin eruption accompanied by systemic symptoms or laboratory abnormalities suggestive of DRESS. It is particularly relevant for patients on high-risk medications (e.g., anticonvulsants, allopurinol, antibiotics) who develop rash with eosinophilia, fever, or organ dysfunction.

## Calculation Steps
The RegiSCAR score is computed by summing points across 9 criteria:

1. **Fever ≥38.5°C**: No/Unknown = -1, Yes = 0
2. **Enlarged lymph nodes (≥2 sites, >1 cm)**: No/Unknown = 0, Yes = +1
3. **Atypical lymphocytes**: No/Unknown = 0, Yes = +1
4. **Eosinophilia**:
   - 0–699 cells/µL or <10% = 0
   - 700–1,499 cells/µL or 10–19.9% = +1
   - ≥1,500 cells/µL or ≥20% = +2
5. **Skin rash extent >50% BSA**: No/Unknown = 0, Yes = +1
6. **At least two of: edema, infiltration, purpura, scaling**:
   - No = -1, Yes = +1, Unknown = 0
7. **Biopsy suggesting DRESS**: No = -1, Yes/Unknown = 0
8. **Internal organ involved**: 0 organs = 0, 1 organ = +1, ≥2 organs = +2
9. **Resolution in ≥15 days**: No/Unknown = -1, Yes = 0
10. **Alternative diagnoses excluded (by ≥3 biological investigations)**: No/Unknown = 0, Yes = +1

## Interpretation
| Score | Classification |
|-------|---------------|
| < 2   | No case       |
| 2–3   | Possible DRESS |
| 4–5   | Probable DRESS |
| ≥ 6   | Definite DRESS |

## How to Run
bash
python "RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Kardaun SH, et al. Drug reaction with eosinophilia and systemic symptoms (DRESS): an original multisystem adverse drug reaction. Results from the prospective RegiSCAR study. Br J Dermatol. 2013;169(5):1071-1080.
- RegiSCAR Group. Validation of the RegiSCAR scoring system for DRESS. J Am Acad Dermatol. 2014.
- MDCalc: RegiSCAR Score for DRESS. https://www.mdcalc.com/calc/10084/regiscar-score-drug-reaction-eosinophilia-systemic-symptoms-dress