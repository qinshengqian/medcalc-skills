---
name: ROX Index
description: Predicts risk of intubation in patients receiving high-flow nasal cannula (HFNC) or noninvasive ventilation by combining SpO2/FiO2 ratio with respiratory rate
inputs:
  - name: spo2
    type: float
    description: Peripheral oxygen saturation in percentage (e.g., 90 for 90%)
  - name: fio2
    type: float
    description: Fraction of inspired oxygen in percentage (e.g., 60 for 60%)
  - name: respiratory_rate
    type: float
    description: Respiratory rate in breaths per minute
outputs:
  - name: rox_index
    type: float
    description: ROX Index value
  - name: risk_category
    type: string
    description: Risk category (Low/Intermediate/High)
---

# ROX Index

## Description
The ROX Index is a bedside tool used to predict the likelihood of intubation failure in patients receiving high-flow nasal cannula (HFNC) oxygen therapy or noninvasive ventilation. It integrates three key physiologic parameters: oxygen saturation (SpO2), fraction of inspired oxygen (FiO2), and respiratory rate (RR).

## Clinical Use Case
Used in patients with acute hypoxemic respiratory failure receiving HFNC or noninvasive ventilation (such as CPAP or BiPAP) to assess the risk of treatment failure and need for intubation. Serial measurements are recommended to track trajectory.

## Calculation Steps
1. Obtain SpO2 (%) from pulse oximetry
2. Obtain FiO2 (%) from the oxygen delivery device settings
3. Obtain respiratory rate (breaths/min) from vital signs
4. Calculate SpO2/FiO2 ratio: SpO2 divided by FiO2 (expressed as a fraction, i.e., 60% = 0.6)
5. Calculate ROX Index: (SpO2/FiO2) / Respiratory Rate

Formula: **ROX Index = (SpO2 / FiO2_fraction) / RR**

Where FiO2_fraction = FiO2% / 100

## Interpretation
| ROX Index Value | Risk Category | Interpretation |
|----------------|---------------|---------------|
| ≥ 4.88 | Low | Low risk of intubation; continue current support |
| 3.85 - 4.87 | Intermediate | Intermediate risk; repeat assessment in 1-2 hours |
| < 3.85 | High | High risk of intubation; consider escalation to intubation |

**Important**: Serial measurements are more informative than a single value. A declining ROX index trend suggests impending respiratory failure.

## References
- Roca O, et al. Predicting success of high-flow nasal cannula in pneumonia patients with hypoxemic respiratory failure: The ROX index. J Crit Care. 2019;55:142-148.
- Roca O, et al. ICU admission with high-flow nasal cannula: does the ROX index predict the need for mechanical ventilation? J Crit Care. 2020;60:242-247.

## How to Run

python "ROX Index/scripts/main.py" --patient_id <PATIENT_ID>
