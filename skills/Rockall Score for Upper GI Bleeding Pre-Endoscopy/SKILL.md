---
name: Rockall Score for Upper GI Bleeding (Pre-Endoscopy)
description: Pre-endoscopic Rockall Score for rapid risk stratification of upper GI bleeding before endoscopy, predicting rebleeding risk and mortality based on clinical parameters only.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: pre_endoscopic_rockall_score
    type: integer
    description: Pre-Endoscopy Rockall Score (0-7)
  - name: risk_category
    type: string
    description: Risk category based on the score (low, moderate, high)
  - name: rebleeding_risk
    type: string
    description: Estimated rebleeding risk based on score
  - name: mortality_risk
    type: string
    description: Estimated mortality risk based on score
  - name: clinical_recommendation
    type: string
    description: Recommended disposition and urgency of intervention
---

# Rockall Score for Upper GI Bleeding (Pre-Endoscopy)

## Description
The Pre-Endoscopic Rockall Score is a simplified version of the Rockall Score that uses only clinical parameters available before endoscopy. It provides rapid risk stratification for patients presenting with upper gastrointestinal bleeding (UGIB), helping to predict rebleeding risk and mortality before endoscopic evaluation. This is particularly useful in the emergency department to determine the urgency of endoscopy and appropriate level of care.

## Clinical Use Case
Used at presentation before endoscopy in patients with upper GI bleeding. It helps determine:
- Urgency of endoscopic intervention
- Appropriate level of care (ICU vs. ward vs. outpatient)
- Need for expedited resuscitation before endoscopy

## Calculation Steps

### Step 1: Age Score
| Age | Score |
|-----|-------|
| <60 | 0 |
| 60-79 | 1 |
| ≥80 | 2 |

### Step 2: Shock Score
| Shock Status | Score |
|-------------|-------|
| No shock (SBP ≥100, HR <100) | 0 |
| Tachycardia only (SBP ≥100, HR ≥100) | 1 |
| Hypotension (SBP <100) | 2 |

### Step 3: Comorbidity Score
| Comorbidity | Score |
|------------|-------|
| No major comorbidity | 0 |
| Heart failure, ischemic heart disease, or any major comorbidity | 2 |
| Renal failure, liver failure, or disseminated malignancy | 3 |

### Step 4: Total Score
Sum the three component scores. Maximum Pre-Endoscopy score = 7.

Note: The full Rockall Score adds endoscopic diagnosis (0-2) and stigmata of recent hemorrhage (0-2), for a maximum of 11.

## Interpretation
| Score | Risk Category | Rebleeding Risk | Mortality Risk | Clinical Recommendation |
|-------|--------------|-----------------|----------------|----------------------|
| 0 | Low | <5% | <0.5% | Consider early discharge or outpatient endoscopy; low urgency |
| 1-2 | Low-Moderate | ~5-10% | ~1-3% | Ward admission; elective endoscopy within 24h |
| 3-4 | Moderate-High | ~10-25% | ~5-10% | Ward or step-down; urgent endoscopy within 12h |
| ≥5 | High | >25% | >15% | ICU admission; emergent endoscopy after resuscitation; highest risk of rebleeding and death |

### Key Clinical Points
- A pre-endoscopic score of 0 identifies patients at very low risk who may be suitable for outpatient management.
- A score ≥3 indicates significant risk requiring inpatient admission and urgent endoscopy.
- A score ≥5 indicates very high risk; these patients need ICU-level care, aggressive resuscitation, and emergent endoscopy.
- Liver failure (cirrhosis with coagulopathy or hepatic encephalopathy) scores the maximum comorbidity points (3), significantly elevating risk.

## References
1. Rockall TA, et al. Risk assessment after acute upper gastrointestinal haemorrhage. Gut. 1996;38(3):322-324.
2. Rockall TA, et al. Selection of patients for early discharge or outpatient care after acute upper gastrointestinal haemorrhage. Lancet. 1996;347:1138-1140.
3. Blatchford O, et al. A risk score to predict need for treatment for upper-gastrointestinal haemorrhage. Lancet. 2000;356:1318-1321.
4. Stanley AJ, Laine L. Management of acute upper gastrointestinal bleeding. BMJ. 2019;364:l536.

## How to Run
bash
python "Rockall Score for Upper GI Bleeding Pre-Endoscopy/scripts/main.py" --patient_id <PATIENT_ID>
