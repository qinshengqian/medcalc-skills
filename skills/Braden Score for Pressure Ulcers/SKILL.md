---
name: Braden Score for Pressure Ulcers
description: Predicts pressure ulcer risk based on sensory perception, moisture, activity, mobility, nutrition, and friction/shear.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: sensory_perception_score
    type: integer
    description: Score for sensory perception (1-4)
  - name: moisture_score
    type: integer
    description: Score for moisture exposure (1-4)
  - name: activity_score
    type: integer
    description: Score for physical activity level (1-4)
  - name: mobility_score
    type: integer
    description: Score for ability to change body position (1-3)
  - name: nutrition_score
    type: integer
    description: Score for usual food intake pattern (1-4)
  - name: friction_shear_score
    type: integer
    description: Score for friction and shear (1-3)
  - name: total_score
    type: integer
    description: Sum of all subscale scores (6-23)
  - name: risk_level
    type: string
    description: Risk category (Very High, High, Moderate, Mild, No Risk)
---

# Braden Score for Pressure Ulcers

## Description
The Braden Scale is the most widely used tool for predicting pressure ulcer risk. It assesses six clinical subscales to determine a patient's risk level for developing pressure injuries.

## Clinical Use Case
Used on admission and regularly throughout hospitalization to identify patients at risk for pressure ulcers so that preventive measures can be implemented. Commonly used in geriatric, critical care, and long-term care settings.

## Calculation Steps
The Braden Scale evaluates six subscales:

### 1. Sensory Perception (1-4)
- **1 - Completely Limited**: Unresponsive to painful stimuli, or sensory impairment over most of body
- **2 - Very Limited**: Responds only to painful stimuli; sensory impairment limits feeling pain over half of body
- **3 - Slightly Limited**: Responds to verbal commands but cannot always communicate discomfort; sensory impairment in 1-2 extremities
- **4 - No Impairment**: Responds to verbal commands; no sensory deficit limiting ability to feel or voice pain

### 2. Moisture (1-4)
- **1 - Constantly Moist**: Skin kept moist almost constantly by perspiration, urine, etc.
- **2 - Very Moist**: Skin often but not always moist; linen change at least once per shift
- **3 - Occasionally Moist**: Skin occasionally moist; extra linen change ~once a day
- **4 - Rarely Moist**: Skin usually dry; routine linen changes only

### 3. Activity (1-4)
- **1 - Bedfast**: Confined to bed
- **2 - Chairfast**: Severely limited walking ability; cannot bear weight; must be assisted into chair/wheelchair
- **3 - Walks Occasionally**: Walks occasionally during day for short distances; spends majority of time in bed or chair
- **4 - Walks Frequently**: Walks outside room at least twice a day and inside room at least once every 2 hours

### 4. Mobility (1-4)
- **1 - Completely Immobile**: Does not make even slight changes in body or extremity position without assistance
- **2 - Very Limited**: Makes occasional slight changes in position but unable to make frequent or significant changes independently
- **3 - Slightly Limited**: Makes frequent though slight changes in position independently
- **4 - No Limitations**: Makes major and frequent changes in position without assistance

### 5. Nutrition (1-4)
- **1 - Very Poor**: Never eats a complete meal; rarely eats more than 1/3 of food offered; ≤2 servings protein/day; poor fluid intake; no supplement OR NPO/clear liquids/IV >5 days
- **2 - Probably Inadequate**: Rarely eats complete meal; eats about half of food offered; 3 servings protein/day; occasional supplement OR less than optimum tube feeding/TPN
- **3 - Adequate**: Eats over half of most meals; 4 servings protein/day; occasionally refuses meal but takes supplement OR adequate tube feeding/TPN
- **4 - Excellent**: Eats most of every meal; ≥4 servings protein/day; eats between meals; no supplementation needed

### 6. Friction and Shear (1-3)
- **1 - Problem**: Requires moderate to maximum assistance; complete lifting without sliding impossible; frequently slides down; spasticity/contractures/agitation cause constant friction
- **2 - Potential Problem**: Moves feebly or requires minimum assistance; skin probably slides against sheets during moves; maintains good position most of the time but occasionally slides down
- **3 - No Apparent Problem**: Moves independently with sufficient muscle strength; maintains good position at all times

### Total Score and Risk Level
- **Very High Risk**: ≤9
- **High Risk**: 10-12
- **Moderate Risk**: 13-14
- **Mild Risk**: 15-18
- **No Risk**: 19-23

## Interpretation
Lower scores indicate higher risk for pressure ulcer development. A score of 18 or below generally indicates at-risk status. Preventive interventions should be initiated based on the risk level identified.

## References
- Braden BJ, Bergstrom N. Conceptual framework for the study of the etiology of pressure sores. Adv Skin Wound Care. 2000;13(3):143-144.
- Bergstrom N, Braden BJ, Laguzza A, Holman V. The Braden Scale for predicting pressure sore risk. Nurs Res. 1987;36(4):205-210.

## How to Run

python "Braden Score for Pressure Ulcers/scripts/main.py" --patient_id <PATIENT_ID>
