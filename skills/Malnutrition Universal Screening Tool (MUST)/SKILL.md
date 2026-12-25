---
name: Malnutrition Universal Screening Tool (MUST)
description: A 3-step screening tool to identify adults at risk of malnutrition based on BMI, unplanned weight loss, and acute disease effect on nutritional intake.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: bmi_score
    type: integer
    description: MUST component score for BMI (0, 1, or 2)
  - name: weight_loss_score
    type: integer
    description: MUST component score for unplanned weight loss (0, 1, or 2)
  - name: acute_disease_score
    type: integer
    description: MUST component score for acute disease effect on nutritional intake (0 or 2)
  - name: total_must_score
    type: integer
    description: Sum of all three component scores (0-6)
  - name: risk_category
    type: string
    description: Overall malnutrition risk category (Low, Medium, or High)
---

# Malnutrition Universal Screening Tool (MUST)

## Description
MUST is a validated, 5-step screening tool developed by the Malnutrition Advisory Group (MAG) of the British Association for Parenteral and Enteral Nutrition (BAPEN) to identify adults who are at risk of malnutrition. It is widely used in hospital, community, and care home settings.

## Clinical Use Case
Screening for malnutrition risk in adult patients, particularly those with:
- Chronic illness (cancer, COPD, heart failure)
- Unintentional weight loss
- Reduced dietary intake
- Acute illness affecting ability to eat
- Elderly patients

## Calculation Steps

### Step 1: BMI Score
| BMI (kg/m²) | Score |
|-------------|-------|
| > 20.0      | 0     |
| 18.5 - 20.0 | 1     |
| < 18.5      | 2     |

### Step 2: Unplanned Weight Loss Score
| Weight Loss in 3-6 months | Score |
|--------------------------|-------|
| < 5%                     | 0     |
| 5 - 10%                  | 1     |
| > 10%                    | 2     |

### Step 3: Acute Disease Effect Score
| Acute Disease Effect on Nutritional Intake | Score |
|-------------------------------------------|-------|
| No (or patient has had nutritional intake >5 days) | 0     |
| Yes (patient has had or is likely to have no nutritional intake >5 days) | 2     |

### Step 4: Total MUST Score
Sum of Step 1 + Step 2 + Step 3 scores.

### Step 5: Risk Category
| Total Score | Risk Category | Management |
|-------------|---------------|------------|
| 0           | Low           | Routine clinical care; re-screen on policy schedule |
| 1           | Medium        | Observe; dietary advice; re-screen weekly in hospital, monthly in community |
| ≥ 2         | High          | Treat nutritional deficit; refer to dietitian; monitor and review weekly |

## Interpretation
- **Low risk (0):** No immediate nutritional concern. Continue routine care and re-screen per institutional policy.
- **Medium risk (1):** Patient may be at risk of malnutrition. Provide dietary advice, consider nutritional supplements, and re-screen more frequently.
- **High risk (≥2):** Patient is at significant risk of malnutrition. Requires dietitian referral, possible enteral/parenteral nutrition support, and frequent monitoring.

## References
1. Stratton RJ, Hackston A, Longmore D, et al. Malnutrition in hospital outpatients and inpatients: prevalence, concurrent validity and ease of use of the 'malnutrition universal screening tool' ('MUST') for adults. Br J Nutr. 2004;92(5):799-808.
2. BAPEN. Malnutrition Universal Screening Tool (MUST). https://www.bapen.org.uk/must-calculator

## How to Run
bash
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID>


Optional overrides (when clinical data not available in EHR):
bash
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID> --height 170 --weight 65.0
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID> --previous_weight 75.0
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID> --weight_loss_pct 9.3
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID> --acute_disease_score 0
python "Malnutrition Universal Screening Tool (MUST)/scripts/main.py" --patient_id <PATIENT_ID> --bmi_score 2

Note: When height/weight are not available in the EHR, the tool attempts to infer the BMI score from clinical documentation (e.g., "moderate malnutrition" → score 1, "cachectic"/"severe malnutrition" → score 2). If no inference is possible, BMI score defaults to 0 with a warning. You can also use --bmi_score to manually override.

