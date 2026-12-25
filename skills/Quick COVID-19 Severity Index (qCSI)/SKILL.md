---
name: Quick COVID-19 Severity Index (qCSI)
description: Predicts 24-hour risk of critical respiratory illness in patients admitted from the ED with COVID-19
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: spo2
    type: integer
    description: Lowest pulse oximetry value (%) recorded during the first four hours of the patient encounter
  - name: o2_flow_rate
    type: integer
    description: Oxygen flow rate in L/min (use 50 for high-flow nasal cannula)
outputs:
  - name: qcsi_score
    type: integer
    description: Total qCSI score (0-12)
  - name: risk_category
    type: string
    description: Risk category - Low (score ≤3) or High (score >3)
  - name: risk_of_critical_illness
    type: string
    description: Estimated risk of critical respiratory illness at 24 hours
---

# Quick COVID-19 Severity Index (qCSI)

## Description
The Quick COVID-19 Severity Index (qCSI) is a validated clinical prediction tool that estimates the 24-hour risk of critical respiratory illness in patients admitted from the Emergency Department with COVID-19. Critical respiratory illness is defined as requiring oxygen >10 L/min by low-flow device, high-flow device, non-invasive ventilation, invasive ventilation, or death.

## Clinical Use Case
This calculator is used at the time of ED admission for COVID-19 patients to rapidly assess the likelihood of respiratory deterioration within the next 24 hours. It helps clinicians decide on the appropriate level of care (floor vs. ICU) and urgency of escalation.

## Calculation Steps

### Step 1: Respiratory Rate Score
| Respiratory Rate (breaths/min) | Points |
|-------------------------------|--------|
| ≤22                           | 0      |
| 23–28                         | +1     |
| >28                           | +2     |

### Step 2: Pulse Oximetry Score (lowest value in first 4 hours)
| SpO2 (%) | Points |
|----------|--------|
| >92%     | 0      |
| 89–92%   | +2     |
| ≤88%     | +5     |

### Step 3: Oxygen Flow Rate Score
| O2 Flow Rate (L/min) | Points |
|----------------------|--------|
| ≤2                   | 0      |
| 3–4                  | +4     |
| 5–6                  | +5     |

**Note:** For high-flow nasal cannula (flow rates >6 L/min, typically 30-60 L/min), assign the maximum score of +5.

### Step 4: Sum the Points
Total qCSI Score = RR Points + SpO2 Points + O2 Flow Rate Points

## Interpretation
| Score | Risk Category | Risk of Critical Illness at 24 hrs |
|-------|--------------|------------------------------------|
| 0–3   | Low Risk     | ~4%                                |
| >3    | High Risk    | Significantly elevated risk        |

- A score ≤3 indicates a low likelihood of critical respiratory illness and mortality within 24 hours.
- A score >3 suggests a higher likelihood for progression to respiratory failure.
- Patients with higher scores may benefit from higher levels of care (ICU admission, close monitoring).

## References
- Haimovich AD, et al. Development and Validation of the Quick COVID-19 Severity Index. Annals of Internal Medicine. 2020;173(4):263-271.
- MDCalc: https://www.mdcalc.com/calc/10304/quick-covid-19-severity-index-qcsi

## How to Run
bash
python Quick\ COVID-19\ Severity\ Index\ \(qCSI\)/scripts/main.py --patient_id <PATIENT_ID>
