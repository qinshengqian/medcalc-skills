---
name: Rockall Score for Upper GI Bleeding (Complete)
description: Complete Rockall Score for predicting rebleeding risk and mortality after upper GI bleeding, incorporating both clinical and endoscopic findings.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: rockall_score
    type: integer
    description: Total Complete Rockall Score (0-11)
  - name: risk_category
    type: string
    description: Risk category (low, moderate, high) based on the score
  - name: rebleeding_risk
    type: string
    description: Estimated rebleeding risk based on score
  - name: mortality_risk
    type: string
    description: Estimated mortality risk based on score
---

# Rockall Score for Upper GI Bleeding (Complete)

## Description
The Complete Rockall Score is a validated risk assessment tool for patients with upper gastrointestinal bleeding that incorporates both clinical and endoscopic findings. It predicts the risk of rebleeding and mortality following an upper GI bleed. Unlike the pre-endoscopic Rockall Score, the complete version includes endoscopic diagnosis and stigmata of recent hemorrhage.

## Clinical Use Case
Used after endoscopy has been performed to:
- Quantify overall risk of rebleeding and death
- Guide duration of observation and monitoring level
- Determine timing of safe discharge
- Inform need for continued ICU monitoring vs. floor admission

## Calculation Steps

### Component 1: Age
| Age | Score |
|-----|-------|
| < 60 years | 0 |
| 60–79 years | 1 |
| ≥ 80 years | 2 |

### Component 2: Shock (Hemodynamic Status)
| Shock Status | Score |
|-------------|-------|
| No shock (SBP ≥ 100, HR < 100) | 0 |
| Tachycardia (SBP ≥ 100, HR ≥ 100) | 1 |
| Hypotension (SBP < 100) | 2 |

### Component 3: Comorbidity
| Comorbidity | Score |
|------------|-------|
| No major comorbidity | 0 |
| Heart failure, ischemic heart disease, or any other major comorbidity | 2 |
| Renal failure, liver failure, or disseminated malignancy | 3 |

### Component 4: Endoscopic Diagnosis
| Diagnosis | Score |
|-----------|-------|
| No lesion found, or Mallory-Weiss tear | 0 |
| All other diagnoses (e.g., peptic ulcer, erosions, esophagitis) | 1 |
| Upper GI malignancy | 2 |

### Component 5: Stigmata of Recent Hemorrhage (Endoscopic)
| Stigmata | Score |
|----------|-------|
| None, or dark spot only | 0 |
| Blood in upper GI tract, active bleeding, visible vessel, or clot | 2 |

**Total Score = Sum of all 5 components (range 0–11)**

## Interpretation
| Score | Risk Category | Rebleeding Risk | Mortality Risk |
|-------|--------------|----------------|----------------|
| 0–2 | Low | < 5% | < 1% |
| 3–4 | Moderate | 5–25% | 3–10% |
| ≥ 5 | High | > 25% | > 10% |

- **Score 0–2**: Low risk; early discharge with outpatient follow-up may be appropriate
- **Score 3–4**: Moderate risk; inpatient observation recommended; floor admission usually sufficient
- **Score ≥ 5**: High risk; close monitoring needed; consider ICU-level care; early endoscopic intervention if rebleeding occurs

## How to Run
bash
python "Rockall Score for Upper GI Bleeding (Complete)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Rockall TA, Logan RF, Devlin HB, Northfield TC. Risk assessment after acute upper gastrointestinal haemorrhage. Gut. 1996;38(3):316-321.
2. Rockall TA, et al. Selection of patients for early discharge or outpatient care after acute upper gastrointestinal haemorrhage. Lancet. 1996;347:1138-1140.
