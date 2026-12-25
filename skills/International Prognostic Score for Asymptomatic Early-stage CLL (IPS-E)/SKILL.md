---
name: International Prognostic Score for Asymptomatic Early-stage CLL (IPS-E)
description: Evaluates prognosis of asymptomatic early-stage chronic lymphocytic leukemia (CLL) by estimating the likelihood of progression to requiring treatment.
inputs:
  - name: ighv_status
    type: string
    description: IGHV mutation status - 'unmutated' or 'mutated'
  - name: lymphocyte_count
    type: float
    description: Absolute lymphocyte count in 10^9/L
  - name: palpable_lymph_nodes
    type: boolean
    description: Whether the patient has palpable lymph nodes
outputs:
  - name: ips_e_score
    type: integer
    description: Total IPS-E score (0-3)
  - name: risk_category
    type: string
    description: Risk category based on score (Low, Intermediate, or High)
---

# International Prognostic Score for Asymptomatic Early-stage CLL (IPS-E)

## Description
The IPS-E is a simple and robust prognostic model for patients with asymptomatic early-stage CLL. It estimates the likelihood that a patient will progress to require treatment, helping guide surveillance intensity and patient counseling.

## Clinical Use Case
This score is used at initial diagnosis of asymptomatic early-stage CLL (Rai 0-II / Binet A-B) to:
- Estimate probability of needing treatment within 2-5 years
- Guide surveillance intervals (more frequent for higher scores)
- Inform patient counseling about disease trajectory
- Identify candidates for clinical trials of early intervention

## Calculation Steps
The IPS-E assigns 1 point for each of the following three criteria:

1. **Unmutated IGHV genes**: IGHV mutation status is determined by sequencing. Unmutated is defined as ≥98% identity to germline.
2. **Absolute lymphocyte count >15×10⁹/L**: Based on the baseline CBC at diagnosis.
3. **Palpable lymph nodes**: Physical examination finding of any palpable lymphadenopathy.

Total score ranges from 0 to 3.

## Interpretation

| Score | Risk Category | 2-Year Treatment-Free Survival | 5-Year Treatment-Free Survival |
|-------|--------------|-------------------------------|-------------------------------|
| 0 | Low | ~95% | ~80% |
| 1 | Intermediate | ~85% | ~55% |
| 2-3 | High | ~65% | ~30% |

- **Low risk (0 points)**: Patients may be suitable for standard monitoring without immediate treatment.
- **Intermediate risk (1 point)**: More frequent monitoring may be warranted.
- **High risk (2-3 points)**: Significantly greater risk of disease progression; consider more frequent monitoring, patient counseling about likely need for treatment, and potential enrollment in clinical trials of early intervention.

## How to Run
bash
python "International Prognostic Score for Asymptomatic Early-stage CLL (IPS-E)/scripts/main.py" --patient_id <PATIENT_ID>



## References
- Condoluci A, et al. International prognostic score for asymptomatic early-stage chronic lymphocytic leukemia. Blood. 2020;135(21):1859-1869.
- Molica S, et al. Validation of the IPS-E in independent cohorts.