---
name: Early Cardiovascular Health Risk Score
description: Determine overall cardiovascular health in the present time using 10 organ system evaluations including blood pressure, imaging, labs, and functional assessments.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Number of abnormal domains out of 10
  - name: category
    type: string
    description: Overall cardiovascular health category (Excellent, Good, Fair, Poor)
  - name: domain_details
    type: string
    description: Domain-by-domain breakdown of normal/abnormal status
---

# Early Cardiovascular Health Risk Score

## Description
The Early Cardiovascular Health Risk Score is a composite clinical assessment tool developed in collaboration with preventive cardiology experts to provide a "real time" evaluation of a patient's overall cardiovascular health. It integrates 10 distinct organ system evaluations to generate a comprehensive picture of current cardiovascular status. This calculator correlates with the ACC/AHA 10-year risk calculators.

## Clinical Use Case
This tool is intended for use in preventive cardiology clinics to:
- Establish a baseline cardiovascular health profile
- Identify which modifiable risk domains need the most attention
- Track changes in cardiovascular health over time
- Prioritize lifestyle and pharmacological interventions

## Calculation Steps
The score evaluates 10 domains and counts the number with abnormalities:

1. **BP at rest**: Abnormal if systolic ≥ 140 mmHg or diastolic ≥ 90 mmHg
2. **BP post mild exercise**: Abnormal if systolic ≥ 200 mmHg or diastolic ≥ 100 mmHg
3. **Carotid intima-media thickness (CIMT)**: Abnormal if mean IMT ≥ 0.9 mm or plaque detected
4. **Abdominal aorta ultrasound**: Abnormal if diameter ≥ 3.0 cm (aneurysm) or plaque present
5. **Retinal photography**: Abnormal if signs of retinopathy (microaneurysms, hemorrhages, exudates)
6. **Microalbuminuria**: Abnormal if urine ACR ≥ 3.0 mg/mmol
7. **NT-proBNP** (used as surrogate for pro-BNP): Abnormal if > 125 pg/mL
8. **ECG 12-lead**: Abnormal if LVH, ischemic changes, or other significant abnormalities
9. **Cardiac ultrasound LVMI**: Abnormal if > 115 g/m² (male) or > 95 g/m² (female)
10. **Large vessel endothelial function**: Abnormal if impaired or borderline impaired

**Scoring Categories:**
- Excellent: 0 abnormal domains
- Good: 1-3 abnormal domains
- Fair: 4-6 abnormal domains
- Poor: 7-10 abnormal domains

## Interpretation
- **Excellent**: No current evidence of cardiovascular organ damage; maintain current preventive strategies
- **Good**: Minor abnormalities detected; targeted interventions for affected domains recommended
- **Fair**: Multiple domains affected; aggressive multifactorial intervention warranted
- **Poor**: Extensive cardiovascular involvement; intensive management and close follow-up required

## How to Run
bash
python Early Cardiovascular Health Risk Score/scripts/main.py --patient_id <PATIENT_ID>


## References
- Goff DC, Lloyd-Jones DM, Bennett G, et al. 2013 ACC/AHA guideline on the assessment of cardiovascular risk. Circulation 2014 June 24, 129 (25 Suppl 2): S49-73
- QxMD Early Cardiovascular Health Risk Score calculator: https://qxmd.com/calculate/calculator_853/early-cardiovascular-health-risk-score