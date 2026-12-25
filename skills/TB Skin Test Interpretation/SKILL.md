---
name: TB Skin Test Interpretation
description: Interprets Tuberculin Skin Test (PPD/TST) results based on induration measurement and patient risk category per CDC/ATS guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to look up clinical data from the EHR.
outputs:
  - name: induration_mm
    type: float
    description: The measured induration in millimeters.
  - name: risk_category
    type: string
    description: The risk category determined for the patient (high_risk_5mm, moderate_risk_10mm, low_risk_15mm).
  - name: threshold_mm
    type: integer
    description: The positivity threshold in mm for the determined risk category.
  - name: result
    type: string
    description: The interpretation result (Positive or Negative).
  - name: window_period_note
    type: string
    description: Note about window period repeat testing if applicable.
---

# TB Skin Test Interpretation

## Description
The Tuberculin Skin Test (TST), also known as the PPD test or Mantoux test, is used to detect latent tuberculosis infection (LTBI). Interpretation of the test depends on the size of induration measured 48–72 hours after placement and the patient's individual risk factors.

## Clinical Use Case
This calculator is used when a patient has had a PPD/TST placed and the induration has been measured. It determines whether the result should be classified as positive or negative based on the patient's risk category per CDC/ATS guidelines.

## Calculation Steps

### Step 1: Determine Risk Category
Classify the patient into one of three risk categories based on their clinical history:

**Category 1 – High Risk (≥5 mm threshold):**
- Recent close contacts of persons with infectious TB disease
- Persons with fibrotic changes on chest radiograph consistent with prior TB
- Patients with organ transplants and other immunosuppressed patients (including those receiving ≥15 mg/day of prednisone equivalent for ≥1 month)
- Persons with HIV infection

**Category 2 – Moderate Risk (≥10 mm threshold):**
- Recent immigrants from high-prevalence countries
- Injection drug users
- Residents and employees of high-risk congregate settings (correctional facilities, nursing homes, homeless shelters, etc.)
- Mycobacteriology laboratory personnel
- Persons with certain clinical conditions (silicosis, diabetes mellitus, chronic renal failure, some hematologic disorders, body weight ≥10% below ideal, gastrectomy, jejunoileal bypass)
- Children <4 years of age, or infants/children/adolescents exposed to adults at high risk

**Category 3 – Low Risk (≥15 mm threshold):**
- Persons with no known risk factors for TB

### Step 2: Compare Induration to Threshold
- If induration ≥ threshold → **Positive**
- If induration < threshold → **Negative**

### Step 3: Window Period Consideration
For recent contacts of infectious TB who test negative within 8–10 weeks of exposure, a repeat TST is recommended after the window period (8–10 weeks post-exposure), as the immune response may not yet be detectable.

## Interpretation
- **Positive TST**: Suggests latent TB infection (LTBI). Further evaluation (chest radiograph, symptom assessment, consideration of LTBI treatment) is warranted.
- **Negative TST**: Suggests no evidence of TB infection. However, for recent contacts, a negative result within the window period should be repeated after 8–10 weeks.

## References
- CDC. Targeted Tuberculin Testing and Treatment of Latent Tuberculosis Infection. MMWR 2000;49(No. RR-6).
- ATS/CDC/IDSA. Diagnostic Standards and Classification of Tuberculosis in Adults and Children. Am J Respir Crit Care Med 2000;161:1376–1395.
- CDC. TB Elimination: Tuberculin Skin Testing. Fact Sheet.

## How to Run
bash
python "TB Skin Test Interpretation/scripts/main.py" --patient_id <PATIENT_ID>
