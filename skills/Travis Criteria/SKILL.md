---
name: Travis Criteria
description: Predicts risk of needing colectomy in acute severe ulcerative colitis on day 3 of IV steroid therapy.
inputs:
  - name: stool_frequency_day3
    type: integer
    description: Number of stools per day on day 3 of IV steroid treatment
  - name: crp_day3
    type: float
    description: C-reactive protein in mg/L on day 3 of IV steroid treatment
outputs:
  - name: risk_category
    type: string
    description: Risk category (High risk or Low risk) for colectomy
  - name: criteria_met
    type: boolean
    description: Whether Travis criteria are met (high risk)
---

# Travis Criteria

## Description
The Travis Criteria (also known as the Oxford criteria) are used on day 3 of IV steroid therapy for acute severe ulcerative colitis (ASUC) to predict the probability of requiring colectomy during the current hospitalization. The criteria use two simple parameters: stool frequency and C-reactive protein (CRP) level.

## Clinical Use Case
This calculator should be used for patients with acute severe ulcerative colitis who have received 3 days of intravenous corticosteroid therapy. It helps identify patients at high risk of failing medical therapy who may need early escalation to rescue therapy (infliximab or cyclosporine) or surgical consultation.

## Calculation Steps
1. Obtain stool frequency on day 3 of IV steroid treatment
2. Obtain CRP level on day 3 of IV steroid treatment
3. Apply the criteria:
   - **High risk** if: stool frequency > 8/day OR CRP > 45 mg/L
   - **Low risk** if: stool frequency ≤ 8/day AND CRP ≤ 45 mg/L

## Interpretation
- **High risk (criteria met)**: Approximately 85% probability of requiring colectomy on current admission. Early surgical consultation and consideration of rescue therapy (infliximab or cyclosporine) is recommended.
- **Low risk (criteria not met)**: Lower probability of colectomy; continue IV steroids with close monitoring.

## References
- Travis SPL, Farrant JM, Ricketts C, et al. Predicting outcome in severe ulcerative colitis. Gut. 1996;38(6):905-910.
- Ho GT, Mowat C, Goddard CJ, et al. Optimizing the use of the Travis criteria for predicting the need for colectomy in acute severe ulcerative colitis. Gut. 2004;53(suppl 3):A20.

## How to Run
bash
python "Travis Criteria/scripts/main.py" --patient_id <PATIENT_ID>
