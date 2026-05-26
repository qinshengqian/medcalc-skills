---
name: ProVent 14 Score for prolonged mechanical ventilation
description: Predicts 1-year mortality risk in patients requiring prolonged mechanical ventilation (≥14 days) using 5 clinical variables measured on day 14.
inputs:
  - name: age
    type: integer
    description: Patient age in years on day 14 of mechanical ventilation
  - name: platelet_count
    type: float
    description: Platelet count on day 14 (x10^3/uL)
  - name: on_vasopressors
    type: boolean
    description: Whether the patient is on vasopressor support on day 14
  - name: requiring_dialysis
    type: boolean
    description: Whether the patient is receiving renal replacement therapy (dialysis) on day 14
  - name: trauma_admission
    type: boolean
    description: Whether the patient was admitted for trauma
outputs:
  - name: provent14_score
    type: integer
    description: Total ProVent 14 Score (0-5)
  - name: one_year_mortality_risk
    type: string
    description: Estimated 1-year mortality risk category
---

# ProVent 14 Score for Prolonged Mechanical Ventilation

## Description
The ProVent 14 Score is a validated prognostic model that predicts 1-year mortality in patients who have received ≥14 days of mechanical ventilation. It uses 5 simple clinical variables measured on day 14 of mechanical ventilation to stratify patients by their risk of death within one year. These data may help inform discussions with patients or their surrogates about values and preferences for ongoing care.

## Clinical Use Case
- Patients who have been mechanically ventilated for ≥14 days
- Guidance for goals-of-care discussions and prognosis counseling
- Decision support for tracheostomy placement and long-term care planning
- Identifying patients who may benefit from continued aggressive support vs. palliative approaches

## Calculation Steps
1. **Age**: Assign 1 point if age ≥60 years; 0 points if age <60 years
2. **Platelet count**: Assign 1 point if platelet count <150 ×10³/uL on day 14; 0 points if ≥150 ×10³/uL
3. **Vasopressor use**: Assign 1 point if the patient is on vasopressors on day 14; 0 points if not
4. **Renal replacement therapy**: Assign 1 point if the patient is receiving dialysis on day 14; 0 points if not
5. **Trauma admission**: Assign 1 point if the patient was admitted for trauma; 0 points if not
6. **Total score**: Sum all points (range 0–5)

## Interpretation
| Score | 1-Year Mortality Risk |
|-------|----------------------|
| 0     | ~15%                 |
| 1     | ~35%                 |
| 2     | ~56%                 |
| 3     | ~81%                 |
| 4–5   | >90%                 |

A score of 0 indicates the most favorable prognosis, while scores ≥3 indicate very high 1-year mortality risk and should prompt serious goals-of-care discussions.

## References
1. Carson SS, Kahn JM, Hough CL, et al. A multicenter mortality prediction model for patients receiving prolonged mechanical ventilation. Crit Care Med. 2012;40(4):1171–1176.
2. Hough CL, Caldwell ES, Cox CE, et al. Development and validation of a mortality prediction model for patients receiving 14 days of mechanical ventilation. Crit Care Med. 2015;43(11):2339–2345.
3. Leroy G, Devos P, Lambiotte F, et al. One-year mortality in patients requiring prolonged mechanical ventilation: multicenter evaluation of the ProVent score. Crit Care. 2014;18(4):R155.
4. Kim WY, Jo EJ, Eom JS, et al. Validation of the Prognosis for Prolonged Ventilation (ProVent) score in patients receiving 14 days of mechanical ventilation. J Crit Care. 2018;44:249–254.

## How to Run
bash
python "ProVent 14 Score for prolonged mechanical ventilation/scripts/main.py" --patient_id <PATIENT_ID>
