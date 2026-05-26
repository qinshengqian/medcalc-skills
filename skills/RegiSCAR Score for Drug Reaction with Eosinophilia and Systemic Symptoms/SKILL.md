---
name: RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)
description: Diagnoses drug reaction with eosinophilia and systemic symptoms (DRESS) using the validated RegiSCAR scoring system. Classifies cases as No, Possible, Probable, or Definite DRESS.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_score
    type: integer
    description: The total RegiSCAR score (range -4 to +9)
  - name: likelihood
    type: string
    description: Classification of DRESS likelihood (No DRESS, Possible DRESS, Probable DRESS, Definite DRESS)
---

# RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)

## Description
The RegiSCAR score is a validated diagnostic criteria system used to classify suspected cases of Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS), also known as Drug-Induced Hypersensitivity Syndrome (DIHS). DRESS is a severe, potentially life-threatening adverse drug reaction characterized by rash, fever, lymphadenopathy, eosinophilia, and internal organ involvement. The RegiSCAR scoring system assigns points based on clinical and laboratory findings to determine the likelihood of DRESS.

## Clinical Use Case
This calculator should be used when a patient presents with:
- A new-onset skin rash (especially morbilliform) following drug exposure
- Fever and systemic symptoms suggestive of a hypersensitivity reaction
- Eosinophilia and/or atypical lymphocytes on laboratory testing
- Evidence of internal organ involvement (hepatic, renal, hematologic, etc.)
- Timing consistent with drug-induced reaction (typically 2-8 weeks after drug initiation)

It is particularly important to distinguish DRESS from other cutaneous adverse drug reactions (like simple morbilliform drug eruption) and from infections that can mimic DRESS (EBV, CMV, hepatitis viruses).

## Calculation Steps

1. **Fever ≥ 38.5°C**: Score -1 if No/Unknown; 0 if Yes
2. **Enlarged lymph nodes (≥2 sites, >1 cm)**: Score 0 if No/Unknown; +1 if Yes
3. **Atypical lymphocytes**: Score 0 if No/Unknown; +1 if Yes
4. **Eosinophilia**:
   - 0-699 cells/µL or <10%: Score 0
   - 700-1,499 cells/µL or 10-19.9%: Score +1
   - ≥1,500 cells/µL or ≥20%: Score +2
5. **Skin rash extent >50% BSA**: Score 0 if No/Unknown; +1 if Yes
6. **At least two of: edema, infiltration, purpura, scaling**:
   - No: Score -1
   - Yes: Score +1
   - Unknown: Score 0
7. **Biopsy suggesting DRESS**:
   - No: Score -1
   - Yes/Unknown: Score 0
8. **Internal organ involved**:
   - 0 organs: Score 0
   - 1 organ: Score +1
   - ≥2 organs: Score +2
9. **Resolution in ≥15 days**: Score -1 if No/Unknown; 0 if Yes
10. **Alternative diagnoses excluded (by ≥3 biological investigations)**: Score 0 if No/Unknown; +1 if Yes

### Score Interpretation
| Score | Classification |
|-------|---------------|
| < 0 | No DRESS |
| 0-1 | Possible DRESS |
| 2 | Probable DRESS |
| 3-9 | Definite DRESS |

## Interpretation
- **No DRESS (< 0)**: The clinical presentation does not meet criteria for DRESS. Evaluate for alternative diagnoses.
- **Possible DRESS (0-1)**: DRESS cannot be confirmed but remains on the differential. Monitor for evolving features and repeat scoring if new data emerges.
- **Probable DRESS (2)**: DRESS is likely. Consider discontinuation of suspected culprit drugs and initiation of supportive care.
- **Definite DRESS (3-9)**: DRESS is confirmed. Immediately discontinue all potential causative medications, avoid introducing new drugs, initiate supportive care, and consider systemic corticosteroids based on severity.

## Critical Actions
If DRESS is suspected or confirmed:
- Discontinue all potential causative medications immediately
- Avoid introducing new medications
- Initiate supportive care (fluids, emollients)
- Monitor laboratory studies (LFTs, CBC, renal function)
- Use extent of organ involvement to guide severity grading and management intensity
- Consider specialist consultations (Dermatology, Allergy/Immunology)
- Record the suspected offending drug in the patient's medical record to avoid future exposure

## How to Run
bash
python RegiSCAR\ Score\ for\ Drug\ Reaction\ with\ Eosinophilia\ and\ Systemic\ Symptoms/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Kardaun SH, Sidoroff A, Valeyrie-Allanore L, et al. Variability in the clinical pattern of cutaneous side-effects of drugs with systemic symptoms: does a DRESS syndrome really exist? Br J Dermatol. 2007;156(3):609-611.
2. Kardaun SH, Sekula P, Valeyrie-Allanore L, et al. Drug reaction with eosinophilia and systemic symptoms (DRESS): an original multisystem adverse drug reaction. Results from the prospective RegiSCAR study. Br J Dermatol. 2013;169(5):1071-1080.
3. Sasidharanpillai S, Rajan J, Joseph NM, et al. Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS): A Systematic Review of Clinical Features, Laboratory Findings, and Management. Cureus. 2022;14(1):e21161.