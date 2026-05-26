---
name: Infective Endocarditis (IE) Mortality Risk Score
description: Predicts 6-month mortality in patients with infective endocarditis based on host factors, IE characteristics, and IE complications.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: history_of_dialysis
    type: boolean
    description: Whether the patient has a history of dialysis
  - name: nosocomial_ie
    type: boolean
    description: Whether the infective endocarditis is nosocomial (healthcare-associated)
  - name: prosthetic_ie
    type: boolean
    description: Whether the infective endocarditis involves a prosthetic valve
  - name: symptoms_gt_1_month
    type: boolean
    description: Whether symptoms were present for more than 1 month before admission
  - name: staph_aureus
    type: boolean
    description: Whether Staphylococcus aureus is the causative organism
  - name: viridans_streptococci
    type: boolean
    description: Whether viridans group streptococci is the causative organism
  - name: aortic_vegetation
    type: boolean
    description: Whether vegetation is present on the aortic valve
  - name: mitral_vegetation
    type: boolean
    description: Whether vegetation is present on the mitral valve
  - name: nyha_3_or_4_hf
    type: boolean
    description: Whether the patient has NYHA class 3 or 4 heart failure
  - name: stroke
    type: boolean
    description: Whether the patient has had a stroke as a complication
  - name: paravalvular_complication
    type: boolean
    description: Whether there is a paravalvular complication (e.g., abscess)
  - name: persistent_bacteremia
    type: boolean
    description: Whether there is persistent bacteremia on repeat cultures
  - name: surgical_treatment
    type: boolean
    description: Whether the patient underwent surgical treatment for IE
outputs:
  - name: ie_mortality_risk_score
    type: integer
    description: Total IE Mortality Risk Score (range approximately -5 to +22)
---

# Infective Endocarditis (IE) Mortality Risk Score

## Description
The IE Mortality Risk Score is a validated clinical prediction rule that estimates 6-month mortality in patients with confirmed infective endocarditis. It integrates host factors, IE characteristics, and IE complications into a single numeric score.

## Clinical Use Case
This score is used at the time of IE diagnosis to risk-stratify patients and guide discussions about prognosis and the urgency of surgical intervention. It is particularly useful in patients with complicated IE (e.g., heart failure, paravalvular abscess, persistent bacteremia) where the balance between medical and surgical management must be carefully weighed.

## Calculation Steps

### Host Factors
| Factor | Points |
|--------|--------|
| Age ≤45 years | 0 |
| Age 46–60 years | +2 |
| Age 61–70 years | +3 |
| Age >70 years | +4 |
| History of dialysis | +3 |

### IE Factors
| Factor | Points |
|--------|--------|
| Nosocomial IE | +2 |
| Prosthetic valve IE | +1 |
| Symptoms >1 month before admission | -1 |
| Staphylococcus aureus | +1 |
| Viridans group streptococci | -2 |
| Aortic vegetation | +1 |
| Mitral vegetation | +1 |

### IE Complications
| Factor | Points |
|--------|--------|
| NYHA class 3 or 4 heart failure | +3 |
| Stroke | +2 |
| Paravalvular complication | +2 |
| Persistent bacteremia | +2 |
| Surgical treatment | -2 |

### Total Score
Sum all applicable points. The score ranges from approximately -5 to +22.

## Interpretation
- **Higher scores** indicate greater 6-month mortality risk.
- Score ≥12: Very high mortality risk (>50% at 6 months)
- Score 8–11: High mortality risk (~30–50%)
- Score 4–7: Intermediate mortality risk (~15–30%)
- Score 0–3: Lower mortality risk (~5–15%)
- Score <0: Lowest mortality risk (<5%)

Key prognostic drivers include NYHA class 3–4 heart failure, dialysis dependence, age >70, paravalvular complications, and persistent bacteremia. Surgical treatment is a protective factor (−2 points), underscoring the importance of timely surgical evaluation in high-risk patients.

## References
- Wang A, et al. Validated Risk Score for Predicting 6-Month Mortality in Infective Endocarditis. J Am Heart Assoc. 2016;5(4):e003016.
- Walker G. Infective endocarditis (IE) mortality risk score. MDCalc. https://www.mdcalc.com/calc/3121/infective-endocarditis-ie-mortality-risk-score

## How to Run
bash
python "Infective Endocarditis (IE) Mortality Risk Score/scripts/main.py" --patient_id <PATIENT_ID>
