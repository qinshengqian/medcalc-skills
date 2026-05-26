---
name: PIRO Score for Community-Acquired Pneumonia
description: Predicts ICU mortality in patients with community-acquired pneumonia using Predisposition, Insult, Response, and Organ dysfunction domains.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: piro_score
    type: integer
    description: Total PIRO score (0-8)
  - name: risk_level
    type: string
    description: Risk category (Low, Mild, High, Very High)
  - name: mortality_estimate
    type: string
    description: Estimated 28-day ICU mortality based on score
---

# PIRO Score for Community-Acquired Pneumonia

## Description
The PIRO Score for Community-Acquired Pneumonia is a staging system that predicts ICU mortality in patients with community-acquired pneumonia (CAP). It classifies patients across four domains: Predisposition, Insult, Response, and Organ dysfunction.

## Clinical Use Case
This score is used for ICU patients with community-acquired pneumonia to stratify mortality risk, guide prognosis discussions, and inform decisions on treatment intensity (e.g., ICU vs. stepdown), aggressive interventions, and adjunctive therapies (e.g., corticosteroids).

## Calculation Steps

### Predisposition (0-2 points)
| Criterion | Points |
|-----------|--------|
| Comorbidities (COPD or immunocompromised) | +1 if Yes |
| Age >70 years | +1 if Yes |

### Insult (0-2 points)
| Criterion | Points |
|-----------|--------|
| Bacteremia | +1 if Yes |
| Multilobar opacities on chest radiograph | +1 if Yes |

### Response (0-2 points)
| Criterion | Points |
|-----------|--------|
| Shock | +1 if Yes |
| Severe hypoxemia | +1 if Yes |

### Organ dysfunction (0-2 points)
| Criterion | Points |
|-----------|--------|
| Acute renal failure | +1 if Yes |
| ARDS | +1 if Yes |

### Total Score: Sum of all domains (0-8)

## Interpretation
| PIRO Score | Risk Level | 28-Day Mortality |
|------------|------------|------------------|
| 0 | Low risk | ~3.6% |
| 1-2 | Mild risk | ~10-15% |
| 3-4 | High risk | ~25-40% |
| 5-8 | Very high risk | Up to 60% or higher |

## Data Sources from EHR
- **patient_information**: Birth date for age calculation
- **diagnostic_record**: Comorbidities (COPD, immunocompromise), septic shock, ARDS, acute kidney injury diagnoses
- **examination_report**: Chest radiograph findings (multilobar opacities), ARDS physiology
- **laboratory_result**: Blood culture results (bacteremia), PaO2/FiO2 ratio for severe hypoxemia, creatinine for renal failure
- **vital_signs**: Hemodynamic data for shock assessment

## How to Run
bash
python "PIRO Score for Community-Acquired Pneumonia/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rello J, Rodriguez A, Lisboa T, et al. PIRO score for community-acquired pneumonia: a new prediction rule for assessment of severity in intensive care unit patients with community-acquired pneumonia. Crit Care Med. 2009;37(2):456-462.
- Lisboa T, Diaz E, Bodi M, et al. PIRO score for community-acquired pneumonia: a new prediction rule for assessment of severity. Crit Care Med. 2010;38(4):1044-1045.