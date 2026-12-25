---
name: Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block
description: Assesses the likelihood of acute myocardial infarction in patients presenting with Left Bundle Branch Block (LBBB) using the modified Sgarbossa criteria including the ST/S ratio.
inputs:
  - name: lbbb_present
    type: boolean
    description: Whether Left Bundle Branch Block is present on ECG (required for criteria to be applicable)
  - name: concordant_st_elevation_mm
    type: float
    description: Maximum concordant ST elevation in any lead in millimeters
  - name: concordant_st_depression_v1_v3_mm
    type: float
    description: Maximum concordant ST depression in leads V1-V3 in millimeters
  - name: max_st_s_ratio
    type: float
    description: Maximum ST/S ratio (ST elevation / S-wave depth) in any lead with discordant ST elevation
outputs:
  - name: total_score
    type: integer
    description: Modified Sgarbossa total score (0-10)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
  - name: applicable
    type: boolean
    description: Whether the criteria are applicable (requires LBBB)
---

# Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block

## Description
The Modified Sgarbossa Criteria are used to diagnose acute myocardial infarction (MI) in patients who present with Left Bundle Branch Block (LBBB) on their ECG. LBBB normally obscures the typical ST-T changes used to diagnose MI, making it difficult to identify ongoing infarction. The modified criteria improve upon the original Sgarbossa criteria by replacing the absolute discordant ST elevation threshold with the ST/S ratio.

## Clinical Use Case
This calculator should be used when a patient presents with symptoms concerning for acute MI AND has LBBB on their ECG. It helps differentiate true acute MI from benign LBBB-related repolarization changes.

**IMPORTANT: This criteria is ONLY applicable when LBBB is present. If no LBBB is present, the criteria cannot be applied.**

## Calculation Steps
The Modified Sgarbossa Criteria consist of three components:

1. **Concordant ST Elevation** (≥1 mm in any lead): **5 points**
   - ST segment elevation that is in the same direction as the QRS complex
   - Measured at the J-point

2. **Concordant ST Depression** (≥1 mm in V1-V3): **3 points**
   - ST segment depression in leads V1, V2, or V3
   - Concordant with the predominantly negative QRS in these leads

3. **Excessively Discordant ST Elevation** (ST/S ratio ≥0.25 in any lead): **2 points**
   - The ratio of ST elevation to the depth of the S-wave
   - This replaces the original criterion of ≥5 mm discordant ST elevation
   - The ST/S ratio is more specific for true MI

**Total Score**: Sum of points from all positive criteria

## Interpretation
- **Score ≥ 3**: Highly suggestive of acute MI (specificity >90%)
- **Score < 3**: Acute MI less likely, but cannot be excluded; serial ECGs and troponins recommended
- **Not applicable**: If LBBB is not present, the criteria cannot be used

## References
- Smith SW et al. Electrocardiographic differentiation of early repolarization from subtle anterior ST-segment elevation myocardial infarction. Ann Emerg Med. 2012.
- Sgarbossa EB et al. GUSTO-I Investigators. Diagnostic and prognostic implications of ST-segment elevation in leads V1-V3 with LBBB. J Electrocardiol. 1996.
- Modified criteria proposed by Smith et al. using ST/S ratio ≥0.25

## How to Run

python "Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block/scripts/main.py" --patient_id <PATIENT_ID>
