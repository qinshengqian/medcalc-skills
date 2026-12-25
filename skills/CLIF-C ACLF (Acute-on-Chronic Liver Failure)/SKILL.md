---
name: CLIF-C ACLF (Acute-on-Chronic Liver Failure)
description: Predicts mortality in acute-on-chronic liver failure by assessing organ failure severity across 6 organ systems plus WBC count
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: clif_c_aclf_score
    type: integer
    description: Total CLIF-C ACLF score (sum of organ failure scores + WBC points)
  - name: aclf_grade
    type: integer
    description: ACLF grade (0, 1, 2, or 3) based on number of organ failures
  - name: mortality_risk
    type: string
    description: Estimated short-term mortality risk category
---

# CLIF-C ACLF (Acute-on-Chronic Liver Failure)

## Description
The CLIF-C ACLF score assesses the severity of acute-on-chronic liver failure (ACLF) in patients with decompensated cirrhosis. It evaluates organ failure across six organ systems (liver, kidney, brain, coagulation, circulatory, respiratory) and incorporates white blood cell count as a marker of systemic inflammation. The score is used to classify ACLF grade and estimate short-term mortality risk.

## Clinical Use Case
This calculator should be used in adult patients with acute decompensation of cirrhotic liver disease who are suspected of having ACLF. It is particularly useful for:
- Stratifying ACLF severity at admission and during ICU stay
- Estimating 28-day and 90-day mortality
- Guiding discussions about transplant eligibility and escalation of care
- Monitoring response to treatment (recalculating at 48 hours)

It does NOT predict outcome in acute liver failure (without underlying cirrhosis).

## Calculation Steps

### Step 1: Score Each Organ System

**Liver (Bilirubin):**
- <6 mg/dL (<102.6 µmol/L) → 1 point
- 6 to <12 mg/dL (102.6 to <205.2 µmol/L) → 2 points
- ≥12 mg/dL (≥205.2 µmol/L) → 3 points

**Kidney (Creatinine):**
- <2 mg/dL (<176.8 µmol/L) → 1 point
- 2 to <3.5 mg/dL (176.8 to <309.4 µmol/L) → 2 points
- ≥3.5 mg/dL (≥309.4 µmol/L) or on renal replacement therapy → 3 points

**Brain (West-Haven Grade for Hepatic Encephalopathy):**
- Grade 0 → 1 point
- Grade 1-2 → 2 points
- Grade 3-4 → 3 points
- Patients intubated due to hepatic encephalopathy (not respiratory failure) → 3 points

**Coagulation (INR):**
- <2.0 → 1 point
- 2.0 to <2.5 → 2 points
- ≥2.5 → 3 points

**Circulatory (MAP and Vasopressors):**
- MAP ≥70 mmHg → 1 point
- MAP <70 mmHg → 2 points
- Any MAP with vasopressors → 3 points

**Respiratory (PaO2/FiO2 ratio):**
- >300 → 1 point
- >200 to 300 → 2 points
- ≤200 or intubated for respiratory failure → 3 points

### Step 2: WBC Score
- WBC <18 × 10³ cells/µL → 0 points
- WBC ≥18 × 10³ cells/µL → 1 point

### Step 3: Total CLIF-C ACLF Score
Sum all organ failure scores (1-3 each) + WBC score (0 or 1).
Range: 6 (no organ failure, low WBC) to 19 (all organs severely failed, high WBC).

### Step 4: Determine ACLF Grade
An organ is considered "failed" if its score is ≥2.
- **ACLF Grade 0:** No organ failure (all organs score 1)
- **ACLF Grade 1:** Single organ failure (one organ scores ≥2), or specific criteria with coagulation/circulatory/respiratory failure
- **ACLF Grade 2:** Two organ failures
- **ACLF Grade 3:** Three or more organ failures

## Interpretation

| ACLF Grade | 28-day Mortality | 90-day Mortality |
|------------|------------------|------------------|
| Grade 0 (No ACLF) | ~5% | ~12% |
| Grade 1 | ~22% | ~32% |
| Grade 2 | ~32% | ~45% |
| Grade 3 | ~77% | ~85% |

Higher CLIF-C ACLF scores indicate worse prognosis:
- Score <35: Relatively favorable short-term outcome
- Score 35-49: Intermediate risk
- Score 50-64: High risk, transplant evaluation recommended
- Score ≥65: Very high mortality (>50% 28-day), may represent threshold of futility for ongoing ICU care without transplant

**Key Management Points:**
- The score can be recalculated after 48 hours as a marker of response to treatment
- If there is no ACLF (grade 0), the CLIF-C AD (acute decompensation) score should be used instead
- Early transplant evaluation is recommended for ACLF grade 2-3 patients
- A score ≥70 after 48 hours of ICU care may represent a threshold of futility

## References
1. Moreau R, Jalan R, Gines P, et al. Acute-on-chronic liver failure is a distinct syndrome that develops in patients with acute decompensation of cirrhosis. Gastroenterology. 2013;144(7):1426-1437.
2. Jalan R, Saliba F, Pavesi M, et al. Development and validation of a prognostic score to predict mortality in patients with acute-on-chronic liver failure. J Hepatol. 2014;61(5):1038-1047.
3. Engelmann C, Thomsen KL, Zakeri N, et al. Validation of CLIF-C ACLF score to define a threshold for futility of intensive care support for patients with acute-on-chronic liver failure. Crit Care. 2018;22(1):254.

## How to Run
bash
python "CLIF-C ACLF (Acute-on-Chronic Liver Failure)/scripts/main.py" --patient_id <PATIENT_ID>
