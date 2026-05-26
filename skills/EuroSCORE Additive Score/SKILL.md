---
name: EuroSCORE Additive Score
description: Estimates operative mortality risk for adult cardiac surgery using a simple additive scoring system based on patient, cardiac, and operative factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: additive_score
    type: integer
    description: The total EuroSCORE Additive Score (0–33+), which approximates predicted operative mortality percentage
  - name: risk_category
    type: string
    description: Qualitative risk category (Low: 0–2, Moderate: 3–5, High: 6+)
---

# EuroSCORE Additive Score

## Description
The additive EuroSCORE (European System for Cardiac Operative Risk Evaluation) is a validated bedside tool for estimating in-hospital mortality after adult cardiac surgery. It assigns integer weights to 17 risk factors across three domains — patient-related, cardiac-related, and operation-related — and sums them to produce a score that approximates predicted mortality as a percentage.

## Clinical Use Case
Used preoperatively to:
- Estimate operative mortality risk for adult patients undergoing cardiac surgery
- Facilitate shared decision-making and informed consent discussions
- Compare institutional outcomes against a risk-adjusted benchmark
- Complement disease-specific risk models (e.g., RiskE for active infective endocarditis)

## Calculation Steps

### Patient-Related Factors
| Factor | Condition | Points |
|--------|-----------|--------|
| Age | ≥60 but <70 years | 1 |
| Age | ≥70 but <75 years | 2 |
| Age | ≥75 years | 3 |
| Sex | Female | 1 |
| Chronic lung disease | On long-term bronchodilators or steroids | 1 |
| Extracardiac arteriopathy | Any of: claudication, carotid occlusion >50%, abdominal aortic disease, or amputation for arterial disease | 2 |
| Neurological dysfunction | Severely affecting ambulation or day-to-day functioning | 2 |
| Previous cardiac surgery | Requiring opening of the pericardium | 3 |
| Renal dysfunction | Creatinine >2.26 mg/dL (>200 µmol/L) | 2 |
| Renal dysfunction | Creatinine 1.5–2.26 mg/dL | 1 |
| Active endocarditis | Still on antibiotic treatment at time of surgery | 6 |
| Critical preoperative state | Any of: ventricular tachycardia/fibrillation, aborted sudden death, preoperative inotropes or IABP, preoperative ventilation, CPR, or acute renal failure | 3 |

### Cardiac-Related Factors
| Factor | Condition | Points |
|--------|-----------|--------|
| Unstable angina | Requiring IV nitrates until anesthesia room | 3 |
| LV dysfunction | Moderate (EF 30–50%) | 3 |
| LV dysfunction | Poor (EF <30%) | 6 |
| Recent MI | Within 90 days of surgery | 2 |
| Pulmonary hypertension | Systolic PA pressure >60 mmHg | 2 |

### Operation-Related Factors
| Factor | Condition | Points |
|--------|-----------|--------|
| Emergency | Operation before next working day | 6 |
| Non-isolated CABG | Any major cardiac procedure other than or in addition to CABG | 2 |
| Surgery on thoracic aorta | For disorder of ascending, arch, or descending aorta | 3 |
| Postinfarct septal rupture | - | 4 |

### Total Score
Sum all applicable points. The total approximates predicted operative mortality (%).

## Interpretation
| Score | Risk Category | Approximate Mortality |
|-------|--------------|---------------------|
| 0–2 | Low | <3% |
| 3–5 | Moderate | 3–7% |
| 6–9 | High | 7–15% |
| 10–13 | Very High | 15–25% |
| ≥14 | Extremely High | >25% |

Note: The additive model tends to underestimate risk at high scores and overestimate at low scores. For high-risk patients, the logistic EuroSCORE or EuroSCORE II may be more appropriate.

## How to Run
bash
python "EuroSCORE Additive Score/scripts/main.py" --patient_id <PATIENT_ID>



## References
1. Nashef SAM, Roques F, Michel P, et al. European system for cardiac operative risk evaluation (EuroSCORE). Eur J Cardiothorac Surg. 1999;16(1):9-13.
2. Roques F, Michel P, Goldstone AR, Nashef SA. The logistic EuroSCORE. Eur Heart J. 2003;24(9):881-882.
3. Nashef SAM, Roques F, Sharples LD, et al. EuroSCORE II. Eur J Cardiothorac Surg. 2012;41(4):734-745.