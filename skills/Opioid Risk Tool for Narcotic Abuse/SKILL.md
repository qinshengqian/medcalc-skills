---
name: Opioid Risk Tool (ORT) for Narcotic Abuse
description: Assesses risk of opioid misuse before initiating opioid therapy using 5 gender-specific items (family/substance history, age, preadolescent sexual abuse, psychological disease)
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier
outputs:
  - name: ort_score
    type: integer
    description: Total ORT score (0-13 for males, 0-13 for females)
  - name: risk_category
    type: string
    description: Low (0-3), Moderate (4-7), or High (8-13)
---

# Opioid Risk Tool (ORT) for Narcotic Abuse

## Description
The Opioid Risk Tool (ORT) is a brief, self-report screening tool designed to predict the likelihood of a patient developing aberrant behaviors when prescribed opioids for chronic pain. It consists of 5 items with gender-specific weighting.

## Clinical Use Case
Used before initiating opioid therapy to identify patients at higher risk for opioid misuse. Helps guide medication safety planning and monitoring intensity.

## Calculation Steps
1. Determine patient gender and age
2. Assess 5 risk factors from clinical interview and records:
   - Family history of substance abuse (alcohol, illicit drugs, prescription drugs)
   - Personal history of substance abuse (alcohol, illicit drugs, prescription drugs)
   - Age (16-45 years)
   - History of preadolescent sexual abuse
   - Psychologic disease (depression, OCD, bipolar, schizophrenia)
3. Apply gender-specific scoring:

**Male scoring:**
| Factor | Yes | No |
|--------|-----|-----|
| Family history of substance abuse | 3 | 0 |
| Personal history of substance abuse | 3 | 0 |
| Age 16-45 | 1 | 0 |
| History of preadolescent sexual abuse | 0 | 0 |
| Psychologic disease | 3 | 0 |

**Female scoring:**
| Factor | Yes | No |
|--------|-----|-----|
| Family history of substance abuse | 1 | 0 |
| Personal history of substance abuse | 3 | 0 |
| Age 16-45 | 3 | 0 |
| History of preadolescent sexual abuse | 3 | 0 |
| Psychologic disease | 3 | 0 |

4. Sum scores and categorize:
   - 0-3: Low risk
   - 4-7: Moderate risk
   - 8-13: High risk

## Interpretation
- **Low risk (0-3)**: Opioid therapy may be appropriate with standard monitoring
- **Moderate risk (4-7)**: Enhanced monitoring recommended; consider non-opioid alternatives
- **High risk (8-13)**: Avoid or carefully justify opioids; close monitoring, frequent follow-up, and consider addiction medicine consultation

## References
- Webster LR, Webster RM. Predicting aberrant behaviors in opioid-treated patients: preliminary validation of the Opioid Risk Tool. Pain Med. 2005;6(6):432-442.

## How to Run
bash
python "Opioid Risk Tool for Narcotic Abuse/scripts/main.py" --patient_id <PATIENT_ID>
