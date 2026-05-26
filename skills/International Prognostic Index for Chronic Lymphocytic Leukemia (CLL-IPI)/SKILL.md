---
name: International Prognostic Index for Chronic Lymphocytic Leukemia (CLL-IPI)
description: Calculates the CLL-IPI score to stratify CLL patients into risk categories based on age, TP53 status, IGHV mutation status, beta-2 microglobulin, and clinical stage.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: cll_ipi_score
    type: integer
    description: The total CLL-IPI score (0-10)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High, Very High)
---

# International Prognostic Index for Chronic Lymphocytic Leukemia (CLL-IPI)

## Description
The CLL-IPI is a prognostic model that integrates clinical, laboratory, and molecular markers to predict overall survival and time to first treatment in patients with chronic lymphocytic leukemia. It was developed and validated by the International CLL-IPI working group.

## Clinical Use Case
Used at initial diagnosis of CLL to assess prognosis and guide treatment decisions. Helps differentiate patients who may progress rapidly and need earlier intervention from those with indolent disease.

## Calculation Steps
1. **Age**: Assign 1 point if ≥65 years, 0 points if <65 years
2. **TP53 status**: Assign 4 points if TP53 disruption present (del(17p) by FISH and/or TP53 mutation by sequencing), 0 points if no disruption
3. **IGHV mutation status**: Assign 2 points if IGHV unmutated, 0 points if IGHV mutated
4. **Beta-2 microglobulin**: Assign 2 points if >3.5 mg/L, 0 points if ≤3.5 mg/L
5. **Clinical stage**: Assign 1 point if Rai stage I-IV (intermediate or high risk), 0 points if Rai stage 0 (low risk)

Sum all points to get total CLL-IPI score.

## Risk Categories
| Score | Risk Category |
|-------|---------------|
| 0-1   | Low           |
| 2-3   | Intermediate  |
| 4-6   | High          |
| 7-10  | Very High     |

## Interpretation
- **Low risk (0-1)**: Favorable prognosis, 5-year OS ~93.2%, median TTFT not reached
- **Intermediate risk (2-3)**: Intermediate prognosis, 5-year OS ~79.4%, median TTFT not reached
- **High risk (4-6)**: Poor prognosis, 5-year OS ~63.6%, median TTFT ~31 months
- **Very high risk (7-10)**: Very poor prognosis, 5-year OS ~23.3%, median TTFT ~13 months

## How to Run
bash
python "International Prognostic Index for Chronic Lymphocytic Leukemia (CLL-IPI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- International CLL-IPI working group. An international prognostic index for patients with chronic lymphocytic leukaemia (CLL-IPI): a meta-analysis of individual patient data. Lancet Oncol. 2016;17(6):779-790.
- Rossi D, et al. Beyond the IGHV mutation status: validation of the CLL-IPI in clinical practice. Blood. 2017.