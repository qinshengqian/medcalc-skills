---
name: Age-Adjusted D-dimer for Venous Thromboembolism (VTE)
description: Determines age-adjusted D-dimer threshold to improve specificity of D-dimer testing for VTE exclusion in patients aged 50 and older.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve age and D-dimer values from the EHR.
outputs:
  - name: patient_age
    type: integer
    description: Patient age in years
  - name: d_dimer_value
    type: float
    description: D-dimer test result in µg/L FEU
  - name: standard_threshold
    type: integer
    description: Standard D-dimer threshold (500 µg/L FEU)
  - name: age_adjusted_threshold
    type: integer
    description: Age-adjusted D-dimer threshold (age × 10 for age ≥ 50, otherwise 500 µg/L FEU)
  - name: above_standard_threshold
    type: boolean
    description: Whether D-dimer exceeds the standard threshold
  - name: above_age_adjusted_threshold
    type: boolean
    description: Whether D-dimer exceeds the age-adjusted threshold
  - name: interpretation
    type: string
    description: Clinical interpretation of the result
---

# Age-Adjusted D-dimer for Venous Thromboembolism (VTE)

## Description
The Age-Adjusted D-dimer threshold is a clinical decision rule that modifies the conventional D-dimer cutoff for VTE exclusion based on patient age. For patients aged 50 and older, the threshold is calculated as age × 10 µg/L FEU (instead of the standard 500 µg/L FEU). This adjustment increases the specificity of D-dimer testing in older patients without significantly compromising sensitivity, allowing more patients to avoid unnecessary imaging.

## Clinical Use Case
Used in the evaluation of patients with suspected VTE (deep vein thrombosis or pulmonary embolism) who have a low or moderate pre-test probability (e.g., unlikely Wells score). The age-adjusted D-dimer helps determine whether VTE can be safely ruled out without imaging, particularly in patients over 50 years old where D-dimer levels tend to be elevated due to age, comorbidities, and inflammation.

## Calculation Steps
1. Retrieve the patient's age from the EHR (visit_inpatient table).
2. Retrieve the most recent D-dimer result (FEU units) from the EHR (laboratory_result table).
3. Determine the standard threshold: 500 µg/L FEU.
4. Calculate the age-adjusted threshold:
   - If age < 50: threshold = 500 µg/L FEU
   - If age ≥ 50: threshold = age × 10 µg/L FEU
5. Compare the D-dimer value to both thresholds.
6. Provide interpretation:
   - If D-dimer ≤ age-adjusted threshold: VTE can be considered unlikely (in conjunction with low/moderate pre-test probability), potentially avoiding imaging.
   - If D-dimer > age-adjusted threshold: Further diagnostic imaging (e.g., CTPA, compression ultrasonography) is warranted.

## Interpretation
- **D-dimer ≤ age-adjusted threshold**: In patients with low or moderate pre-test probability, VTE can be safely ruled out without imaging. The negative predictive value is >99%.
- **D-dimer > age-adjusted threshold**: The result is abnormal and does not rule out VTE. Further diagnostic workup with imaging is recommended.
- Note: The age-adjusted cutoff should NOT be used in patients with high pre-test probability, who should proceed directly to imaging regardless of D-dimer result.

## How to Run
bash
python "Age-Adjusted D-dimer for Venous Thromboembolism (VTE)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Douma RA, et al. Using an age-dependent D-dimer cut-off value increases the number of older patients in whom deep vein thrombosis can be safely excluded. Haematologica. 2012;97(10):1507-1513.
2. Righini M, et al. Age-adjusted D-dimer cutoff levels to rule out pulmonary embolism: the ADJUST-PE study. JAMA. 2014;311(11):1117-1124.
3. Schouten HJ, et al. Diagnostic accuracy of conventional or age adjusted D-dimer cut-off values in older patients with suspected venous thromboembolism: systematic review and meta-analysis. BMJ. 2013;346:f2492.