---
name: Respiratory Score for Asthma
description: Stratifies severity of asthma exacerbation in pediatric patients using respiratory rate, retractions, dyspnea, and wheezing (Liu et al.)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total Respiratory Score for Asthma (0-12)
  - name: severity
    type: string
    description: Risk category (Low/Moderate/High)
  - name: component_scores
    type: object
    description: Individual scores for respiratory rate, retractions, dyspnea, and wheezing
---

# Respiratory Score for Asthma

## Description
The Respiratory Score for Asthma (Liu et al.) is a validated clinical tool that stratifies the severity of asthma exacerbation in pediatric patients. It uses four easily assessable clinical parameters to produce a score from 0 to 12.

## Clinical Use Case
This score is used in emergency department and inpatient settings to:
- Quantify the severity of an acute asthma exacerbation at presentation
- Guide treatment intensity and disposition decisions
- Track response to therapy through serial scoring
- Determine whether high-acuity management or standard therapies are appropriate

## Calculation Steps

### 1. Respiratory Rate (age-adjusted)
| Age | ≤60 | 61-69 | ≥70 |
|---|---|---|---|
| <2 months | +1 | +2 | +3 |
| 2 months to <1 year | +1 | +2 | +3 |
| 1 to <2 years | +1 | +2 | +3 |
| 2 to 3 years | +1 | +2 | +3 |
| 4 years | +1 | +2 | +3 |
| 5 years | +1 | +2 | +3 |
| 6 to 12 years | +1 | +2 | +3 |
| >12 years | +1 | +2 | +3 |

### 2. Retractions
- None: 0
- Intercostal: +1
- Intercostal and substernal: +2
- Intercostal, substernal, and supraclavicular: +3

### 3. Dyspnea
- Normal feeding, vocalizations, and activity: 0
- 1 of the following: difficulty feeding, decreased vocalization, or agitated: +1
- 2 of the following: difficulty feeding, decreased vocalization, or agitated: +2
- Stops feeding, no vocalizations, or drowsy or confused: +3

### 4. Wheezing
- Normal breathing, no wheezing present: 0
- End-expiratory wheeze only: +1
- Expiratory wheeze only (greater than end-expiratory wheeze): +2
- Inspiratory and expiratory wheeze and/or diminished breath sounds: +3

### Total Score = Sum of all components (0-12)

## Interpretation
- **Low risk (0-4):** Consider systemic corticosteroids and bronchodilator therapy. Rescore frequently. May be appropriate for discharge if scores remain low.
- **Moderate risk (5-8):** Systemic corticosteroids and bronchodilator therapy. If score remains moderate after several hours, consider inpatient management.
- **High risk (9-12):** Intensive bronchodilator therapy, systemic corticosteroids, and magnesium sulfate. Strongly consider ICU admission for persistent high scores.

## How to Run
bash
python "Respiratory Score for Asthma/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Liu LL, et al. Respiratory Score for Asthma. MDCalc. https://www.mdcalc.com/calc/10236/respiratory-score-asthma-liu-et-al
- Seattle Children's Hospital Asthma Pathway