---
name: Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block
description: Diagnoses acute MI in patients with prior LBBB using concordant and discordant ST-segment criteria
inputs:
  - name: has_lbbb
    type: boolean
    description: Whether the patient has left bundle branch block on ECG
  - name: concordant_st_elevation_mm
    type: float
    description: Maximum concordant ST elevation in mm in leads with positive QRS complex
  - name: concordant_st_depression_v1_v3_mm
    type: float
    description: Maximum concordant ST depression in mm in leads V1-V3
  - name: discordant_st_elevation_mm
    type: float
    description: Maximum discordant ST elevation at J-point in mm
  - name: preceding_s_wave_mm
    type: float
    description: Amplitude of the preceding S-wave in mm for the lead with discordant ST elevation
outputs:
  - name: criteria_met
    type: boolean
    description: Whether any Modified Sgarbossa criterion is met
  - name: criterion_1_concordant_st_elevation
    type: boolean
    description: Concordant ST elevation >= 1 mm in leads with positive QRS
  - name: criterion_2_concordant_st_depression
    type: boolean
    description: Concordant ST depression >= 1 mm in V1-V3
  - name: criterion_3_excessive_discordance
    type: boolean
    description: Discordant ST elevation >= 1 mm AND ST/S ratio >= 25%
  - name: st_s_ratio
    type: float
    description: Ratio of ST elevation to preceding S-wave amplitude
  - name: interpretation
    type: string
    description: Clinical interpretation of the result
---

# Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block

## Description
The Modified Sgarbossa's Criteria (also known as Smith-Modified Sgarbossa Criteria) are used to diagnose acute myocardial infarction in patients who have a pre-existing left bundle branch block (LBBB). LBBB makes standard ECG interpretation for ischemia difficult, and these criteria help identify concerning ST-segment changes.

## Clinical Use Case
Use this calculator when a patient presents with symptoms concerning for acute MI AND has LBBB on their ECG. The criteria are NOT applicable if the patient does not have LBBB.

## Calculation Steps
The Modified Sgarbossa Criteria consist of three components. If ANY criterion is positive, the criteria are met:

1. **Concordant ST elevation ≥1 mm**: ST elevation ≥1 mm in leads with a positive QRS complex (same direction as the QRS)
2. **Concordant ST depression ≥1 mm in V1-V3**: ST depression ≥1 mm in leads V1, V2, or V3
3. **Excessively discordant ST elevation**: ST elevation at the J-point ≥1 mm AND the ST/S ratio ≥25% (i.e., the ST elevation amplitude is at least 25% of the depth of the preceding S-wave). Note: an ST/S ratio of 20% is also very high and almost as specific as 25%.

### Key Difference from Original Sgarbossa
The original Sgarbossa criteria required an ST/S ratio ≥30% for excessively discordant ST elevation. The modified version lowers this threshold to ≥25%, improving sensitivity while maintaining high specificity.

## Interpretation
- **Positive (any criterion met)**: Strongly consider initiating standard MI treatment, including immediate reperfusion therapy options (e.g., PCI), based on clinical context and in consultation with cardiology.
- **Negative (no criterion met)**: If MI suspicion remains, pursue further assessment with serial ECGs, cardiac biomarkers, and potentially imaging (e.g., echocardiography to evaluate wall motion abnormalities).
- **LBBB not present**: The criteria are NOT applicable. Consider other diagnostic approaches for the patient's presentation.

## How to Run
bash
python "Modified Sgarbossa Criteria for MI in LBBB/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Smith SW et al. Electrocardiographic differentiation of early repolarization from subtle anterior STEMI. J Emerg Med. 2012;42(4):e57.
- Sgarbossa EB et al. Diagnostic value of the ECG in LBBB. N Engl J Med. 1996;334:789-793.
- Meyers HP et al. Validation of the modified Sgarbossa criteria for acute coronary occlusion in the setting of LBBB. Heart. 2015;101(20):1618-1624.