---
name: Rockall Score for Upper GI Bleeding (Complete)
description: Complete Rockall Score for predicting rebleeding risk and mortality after upper GI bleeding, incorporating both clinical and endoscopic findings.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: rockall_score
    type: integer
    description: Total Complete Rockall Score (0-11)
  - name: risk_category
    type: string
    description: Risk category based on the score (low, moderate, high)
  - name: rebleeding_risk
    type: string
    description: Estimated rebleeding risk based on score
  - name: mortality_risk
    type: string
    description: Estimated mortality risk based on score
---

# Rockall Score for Upper GI Bleeding (Complete)

## Description
The Complete Rockall Score is a validated risk stratification tool for patients with upper gastrointestinal bleeding (UGIB) that incorporates both clinical and endoscopic findings. It predicts the risk of rebleeding and mortality to guide management decisions including level of care and timing of discharge.

## Clinical Use Case
Used after endoscopy has been performed in patients presenting with upper GI bleeding. It helps determine the appropriate level of monitoring, likelihood of rebleeding, and safe timing for discharge.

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
| Tachycardia (SBP ≥100, HR ≥100) | 1 |
| Hypotension (SBP <100) | 2 |

### Step 3: Comorbidity Score
| Comorbidity | Score |
|------------|-------|
| None | 0 |
| Heart failure, ischemic heart disease, or any major comorbidity | 2 |
| Renal failure, liver failure, or disseminated malignancy | 3 |

### Step 4: Endoscopic Diagnosis Score
| Diagnosis | Score |
|----------|-------|
| Mallory-Weiss tear or no lesion identified | 0 |
| All other diagnoses (e.g., peptic ulcer, erosions, esophagitis) | 1 |
| Upper GI malignancy | 2 |

### Step 5: Stigmata of Recent Hemorrhage Score
| Stigmata | Score |
|---------|-------|
| None or dark spot only | 0 |
| Blood in upper GI tract, adherent clot, or visible vessel | 2 |
| Spurting hemorrhage | 2 |

### Step 6: Total Score
Sum all component scores. Maximum = 11.

## Interpretation
| Score | Risk Category | Rebleeding Risk | Mortality Risk |
|-------|--------------|-----------------|----------------|
| 0-2 | Low | ~4-5% | ~0.1-0.2% |
| 3-4 | Moderate | ~10-15% | ~3-5% |
| ≥5 | High | >25% | >10% |

- **Low risk (0-2):** Consider early discharge with outpatient follow-up.
- **Moderate risk (3-4):** Inpatient observation; endoscopic therapy as indicated.
- **High risk (≥5):** Close monitoring (ICU or step-down); repeat endoscopy may be needed; prolonged observation before discharge.

## References
1. Rockall TA, et al. Risk assessment after acute upper gastrointestinal haemorrhage. Gut. 1996;38(3):322-324.
2. Rockall TA, et al. Selection of patients for early discharge or outpatient care after acute upper gastrointestinal haemorrhage. Lancet. 1996;347:1138-1140.

## How to Run
bash
python "Rockall Score for Upper GI Bleeding Complete/scripts/main.py" --patient_id <PATIENT_ID>
