---
name: Nutrition Risk Screening 2002 (NRS-2002)
description: Screens hospitalized patients for nutritional risk based on nutritional status, disease severity, and age
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total NRS-2002 score (0-7)
  - name: nutritional_risk
    type: string
    description: Whether the patient is at nutritional risk (score >= 3)
  - name: nutritional_status_score
    type: integer
    description: Nutritional status component score (0-3)
  - name: disease_severity_score
    type: integer
    description: Disease severity component score (0-3)
  - name: age_adjustment
    type: integer
    description: Age adjustment score (0 or 1)
---

# Nutrition Risk Screening 2002 (NRS-2002)

## Description
The NRS-2002 is a validated screening tool recommended by ESPEN (European Society for Clinical Nutrition and Metabolism) for identifying patients at nutritional risk in the hospital setting. It evaluates three domains: nutritional status impairment, disease severity (stress metabolism), and age.

## Clinical Use Case
Used for initial nutritional screening of all hospitalized adult patients to determine if they are nutritionally at risk and require a formal nutritional assessment and intervention plan. A score of ≥3 indicates the patient is at nutritional risk.

## Calculation Steps

### Step 1: Assess Nutritional Status (Score 0-3)
| Score | Criteria |
|-------|----------|
| 0 | Normal nutritional status |
| 1 | Weight loss >5% in 3 months; OR food intake 50-75% of normal requirement |
| 2 | Weight loss >5% in 2 months; OR BMI 18.5-20.5 + general condition impaired; OR food intake 25-50% of normal requirement |
| 3 | Weight loss >5% in 1 month (>15% in 3 months); OR BMI <18.5 + general condition impaired; OR food intake 0-25% of normal requirement |

### Step 2: Assess Disease Severity (Score 0-3)
| Score | Criteria |
|-------|----------|
| 0 | Normal nutritional requirements - no stress metabolism |
| 1 | Mild stress - e.g., hip fracture, chronic disease with acute complications (cirrhosis, COPD), hemodialysis, diabetes, oncology |
| 2 | Moderate stress - e.g., major abdominal surgery, stroke, severe pneumonia, hematologic malignancy |
| 3 | Severe stress - e.g., head injury, bone marrow transplantation, ICU patients with APACHE >10, mechanical ventilation |

### Step 3: Age Adjustment
- Age ≥70 years: Add 1 point
- Age <70 years: Add 0 points

### Step 4: Calculate Total Score
Total Score = Nutritional Status Score + Disease Severity Score + Age Adjustment

### Interpretation
- Total Score < 3: Not at nutritional risk; routine screening should be repeated weekly
- Total Score ≥ 3: Patient is nutritionally at risk; nutritional care plan should be initiated

## How to Run
bash
python "Nutrition Risk Screening 2002 (NRS-2002)/scripts/main.py" --patient_id <PATIENT_ID>



## References
1. Kondrup J, Rasmussen HH, Hamberg O, Stanga Z; Ad Hoc ESPEN Working Group. Nutritional risk screening (NRS 2002): a new method based on an analysis of controlled clinical trials. Clin Nutr. 2003;22(3):321-336.
2. Kondrup J, Allison SP, Elia M, Vellas B, Plauth M. ESPEN guidelines for nutrition screening 2002. Clin Nutr. 2003;22(4):415-421.