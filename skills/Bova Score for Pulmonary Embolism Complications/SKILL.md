---
name: Bova Score for Pulmonary Embolism Complications
description: Predicts 30-day risk of PE-related complications in hemodynamically stable patients with confirmed acute pulmonary embolism.
inputs:
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg. Must be >=90 for Bova scoring eligibility.
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: troponin_elevated
    type: boolean
    description: Whether cardiac troponin is elevated above the lab-specific upper reference limit
  - name: rv_dysfunction
    type: boolean
    description: Evidence of right ventricular dysfunction on imaging (CT: RV/LV ratio >1 on short axis; TTE: RV/LV ratio >0.9, sPAP >30, RV end diastolic diameter >30mm, RV dilation, or free wall hypokinesis)
outputs:
  - name: bova_score
    type: integer
    description: Total Bova Score (0-7)
  - name: bova_stage
    type: string
    description: Risk stage - Stage I (0-2 points, low risk), Stage II (3-4 points, intermediate risk), Stage III (>4 points, high risk)
  - name: pe_complication_rate_30d
    type: string
    description: 30-day PE-related complication rate for the assigned stage
  - name: pe_mortality_rate_30d
    type: string
    description: 30-day PE-related mortality rate for the assigned stage
---

# Bova Score for Pulmonary Embolism Complications

## Description
The Bova Score predicts 30-day risk of PE-related complications (death from PE, hemodynamic collapse, or recurrent nonfatal PE) in hemodynamically stable patients (sBP ≥90 mmHg) with confirmed acute pulmonary embolism.

## Clinical Use Case
Use ONLY in hemodynamically stable patients (sBP ≥90) with confirmed acute PE. This score helps determine the appropriate level of monitoring and whether advanced therapy beyond anticoagulation should be considered.

## Calculation Steps
1. **Systolic BP**: If 90-100 mmHg → +2 points; if >100 mmHg → 0 points (if <90, patient is not eligible)
2. **Elevated cardiac troponin**: Yes → +2 points; No → 0 points (use standard assay and lab cutoff)
3. **RV dysfunction on imaging**: Yes → +2 points; No → 0 points
   - CT criteria: RV/LV ratio >1 on short-axis diameter
   - TTE criteria: RV/LV ratio >0.9, sPAP >30, RV end diastolic diameter >30mm, RV dilation, or free wall hypokinesis
4. **Heart rate ≥110 bpm**: Yes → +1 point; No → 0 points

Total score ranges from 0 to 7.

## Interpretation
| Bova Score | Stage | Risk Level | 30-Day PE-Related Complications | 30-Day PE-Related Mortality |
|------------|-------|------------|--------------------------------|-----------------------------|
| 0-2 | Stage I | Low | 4.4% | 3.1% |
| 3-4 | Stage II | Intermediate | Higher than Stage I | Higher than Stage I |
| >4 | Stage III | High | Highest | Highest |

- **Stage I**: Consider standard treatment (anticoagulation alone)
- **Stage II**: Escalation of care should be considered; monitor in stepdown or higher level
- **Stage III**: Monitor closely with a plan for rescue therapy; consider multidisciplinary discussion regarding advanced management

## References
- Bova C, et al. Eur Respir J 2014; 44:694
- Bova C, et al. Prospective validation. Thromb Res 2018
- MDCalc: https://www.mdcalc.com/calc/4004/bova-score-pulmonary-embolism-complications

## How to Run

python "Bova Score for Pulmonary Embolism Complications/scripts/main.py" --patient_id <PATIENT_ID>
