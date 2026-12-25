---
name: Geriatric-Sensitive Perioperative Cardiac Risk Index | GSCRI
description: Estimate risk of perioperative myocardial infarction or cardiac arrest in patients over 65 undergoing noncardiac surgery, incorporating geriatric-specific risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: gscri_points
    type: integer
    description: Total GSCRI point score (0-7)
  - name: gscri_risk_estimate
    type: string
    description: Estimated risk of perioperative MI or cardiac arrest as a percentage
---

# Geriatric-Sensitive Perioperative Cardiac Risk Index | GSCRI

## Description
The Geriatric-Sensitive Perioperative Cardiac Risk Index (GSCRI) is a cardiac risk prediction model specifically designed and validated for older adults (≥65 years) undergoing noncardiac surgery. It estimates the risk of perioperative myocardial infarction (MI) or cardiac arrest (MICA) and has been shown to be a significantly better predictor of cardiac risk in geriatric patients compared to the Revised Cardiac Risk Index (RCRI).

## Clinical Use Case
Use this calculator for patients aged 65 and older who are being evaluated prior to noncardiac surgery, particularly when traditional risk indices like the RCRI may underestimate risk due to age-related physiologic changes. It is especially useful when elevated biomarkers (e.g., NT-proBNP) or geriatric-specific factors (e.g., frailty, functional decline) suggest higher risk than standard models capture.

## Calculation Steps
The GSCRI assigns points based on 7 clinical variables:

1. **History of Stroke/TIA**: 1 point if present
2. **ASA Class**: 0 points for ASA I-II; 1 point for ASA III; 2 points for ASA IV-V
3. **Surgery Type**: 1 point for major intra-abdominal, intrathoracic, or suprainguinal vascular procedures
4. **Functional Status**: 1 point if functional capacity <4 METs (unable to climb a flight of stairs or perform moderate activities)
5. **Serum Creatinine**: 1 point if creatinine >1.3 mg/dL (or >110 µmol/L)
6. **History of Heart Failure**: 1 point if present
7. **Diabetes**: 1 point if present (including insulin-treated and oral agent-treated)

### Risk Stratification by Total Points
| Points | Estimated MICA Risk |
|--------|---------------------|
| 0      | 0.5%                |
| 1      | 1.0%                |
| 2      | 2.0%                |
| 3      | 4.0%                |
| 4      | 8.0%                |
| 5      | 15.0%               |
| 6      | 25.0%               |
| 7      | 40.0%               |

## Interpretation
- **0-1 points (Low Risk, ≤1%)**: Standard perioperative management; routine monitoring sufficient.
- **2-3 points (Intermediate Risk, 2-4%)**: Consider enhanced surveillance; biomarker monitoring (e.g., postoperative troponin) may be warranted.
- **4+ points (High Risk, ≥8%)**: Heightened vigilance required; consider preoperative cardiology consultation, postoperative troponin surveillance, and higher level of postoperative monitoring (e.g., step-down unit).

## How to Run
bash
python "Geriatric-Sensitive Perioperative Cardiac Risk Index | GSCRI/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Alrezk R, et al. Derivation and Validation of a Geriatric-Sensitive Perioperative Cardiac Risk Index. J Am Heart Assoc. 2017;6(11):e006648. doi:10.1161/JAHA.117.006648
- Lee TH, et al. Derivation and prospective validation of a simple index for prediction of cardiac risk of major noncardiac surgery. Circulation. 1999;100(10):1043-1049.