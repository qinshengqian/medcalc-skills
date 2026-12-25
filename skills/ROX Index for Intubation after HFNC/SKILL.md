---
name: ROX Index for Intubation after HFNC
description: Predicts high-flow nasal cannula (HFNC) failure/need for intubation in patients with acute hypoxemic respiratory failure.
inputs:
  - name: spo2
    type: float
    description: Peripheral oxygen saturation (%). If not directly available, estimated from PaO2 using the oxyhemoglobin dissociation curve.
  - name: fio2
    type: float
    description: Fraction of inspired oxygen (as a decimal, e.g., 0.60 for 60%).
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute.
outputs:
  - name: rox_index
    type: float
    description: The ROX index value, calculated as (SpO2 / FiO2) / Respiratory Rate.
  - name: interpretation
    type: string
    description: Clinical interpretation of the ROX index (low risk, indeterminate, or high risk of HFNC failure).
---

# ROX Index for Intubation after HFNC

## Description
The ROX (Respiratory rate–Oxygenation) index is a validated clinical tool that predicts high-flow nasal cannula (HFNC) failure and the need for intubation in patients with acute hypoxemic respiratory failure. It combines oxygenation (SpO2/FiO2 ratio) with respiratory effort (respiratory rate) into a single bedside metric.

## Clinical Use Case
Use this calculator for patients initiated on HFNC for acute hypoxemic respiratory failure (e.g., pneumonia, ARDS, COVID-19). The ROX index should be calculated at 2, 6, and 12 hours after HFNC initiation and trended over time. Patients in the indeterminate range should be reassessed every 1–2 hours.

## Calculation Steps
1. Obtain SpO2 (%) from pulse oximetry. If SpO2 is not recorded but PaO2 is available from ABG, estimate SpO2 using the standard oxyhemoglobin dissociation curve (e.g., PaO2 ~60 mm Hg ≈ SpO2 ~90%; PaO2 ~64 mm Hg ≈ SpO2 ~93%).
2. Record FiO2 as a decimal fraction (e.g., 0.60 for 60%).
3. Record respiratory rate (breaths/min).
4. Calculate: **ROX Index = (SpO2 / FiO2) / Respiratory Rate**

## Interpretation
| ROX Index | Risk Level | Recommendation |
|-----------|-----------|----------------|
| ≥ 4.88 | Low risk | Continue HFNC; wean FiO2 as tolerated; reevaluate every 2–4 hours |
| 3.85–4.87 | Indeterminate | Optimize HFNC (increase flow, coach closed-mouth breathing); treat underlying cause; reassess in 1–2 hours |
| < 3.85 | High risk | Prepare for early intubation or escalate NIV per local protocol |

**Important:** Never delay intubation when clinical signs indicate impending respiratory decompensation, regardless of the numerical score. Always integrate ROX trends with work of breathing, mental status, vital signs, and pertinent laboratory data.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


### Optional Overrides
When EHR FiO2, SpO2, or respiratory rate values are from post-intubation/ventilator settings (not the HFNC period),
use command-line overrides to supply the correct HFNC-period values:

bash
python scripts/main.py --patient_id <PATIENT_ID> --fio2 0.70 --spo2 90 --rr 35



## References
- Roca O, Caralt B, Messika J, et al. An Index Combining Respiratory Rate and Oxygenation to Predict Risk of Intubation in Patients with Acute Hypoxemic Respiratory Failure. *Am J Respir Crit Care Med*. 2019;199(11):1365-1371.
- MDCalc: ROX Index for Intubation after HFNC. https://www.mdcalc.com/calc/10302/rox-index-intubation-hfnc