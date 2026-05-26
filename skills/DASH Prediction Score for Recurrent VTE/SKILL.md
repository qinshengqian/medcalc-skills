---
name: DASH Prediction Score for Recurrent VTE
description: Predicts the likelihood of recurrent VTE after discontinuing anticoagulation in patients with a first unprovoked VTE, based on D-dimer, Age, Sex, and Hormone use.
inputs:
  - name: d_dimer_result
    type: float
    description: Post-treatment D-dimer value (ng/mL FEU), measured approximately 1 month after stopping anticoagulation
  - name: d_dimer_reference_high
    type: float
    description: Upper limit of normal for the D-dimer assay (ng/mL FEU)
  - name: age
    type: integer
    description: Patient age in years
  - name: sex
    type: string
    description: Patient sex (Male or Female)
  - name: hormone_use_at_onset
    type: boolean
    description: Whether the patient was using hormone therapy (e.g., estrogen) at the time of the index VTE event (only applicable for females)
outputs:
  - name: dash_score
    type: integer
    description: Total DASH prediction score (range -2 to 4)
  - name: risk_category
    type: string
    description: Risk category for VTE recurrence (Low or High)
  - name: annual_recurrence_risk
    type: string
    description: Estimated annual risk of VTE recurrence based on score
---

# DASH Prediction Score for Recurrent VTE

## Description
The DASH Prediction Score is a validated clinical prediction rule that estimates the risk of recurrent venous thromboembolism (VTE) in patients who have completed 3-6 months of anticoagulation for a first unprovoked VTE. The acronym stands for the four components: **D**-dimer, **A**ge, **S**ex, **H**ormone use.

## Clinical Use Case
This score is used when a patient with a first unprovoked VTE has completed at least 3 months of anticoagulation and a decision must be made about whether to continue or discontinue therapy. It helps stratify patients into low-risk and high-risk groups for recurrence, guiding shared decision-making about the duration of anticoagulation.

## Calculation Steps
1. **D-dimer abnormal** (measured ~1 month after stopping anticoagulation): +2 points if abnormal (above reference range), 0 if normal
2. **Age ≤50 years**: +1 point if age ≤50, 0 if age >50
3. **Male patient**: +1 point if male, 0 if female
4. **Hormone use at VTE onset** (if female): -2 points if female AND using hormones at the time of the index VTE, 0 otherwise
5. **Sum all points** to obtain the total DASH score

## Interpretation
| DASH Score | Risk Category | Annual Recurrence Risk | Recommendation |
|------------|---------------|----------------------|----------------|
| ≤1 | Low | ~3.1% | Consider **discontinuing** anticoagulation |
| ≥2 | High | ~9.3% | Consider **continuing** anticoagulation |

A DASH score of 0 corresponds to an annual recurrence risk of approximately 2.4%.

## Important Notes
- Do NOT use in patients with active hemorrhage or signs/symptoms of VTE
- The D-dimer should be measured approximately 1 month after stopping anticoagulation
- The score is meant for stable patients with a first unprovoked VTE
- No decision rule should trump clinical gestalt

## How to Run
bash
python "DASH Prediction Score for Recurrent VTE/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Tosetto A, Iorio A, Marcucci M, et al. Predicting disease recurrence in patients with previous unprovoked venous thromboembolism: a proposed prediction score (DASH). J Thromb Haemost. 2012;10(6):1019-1025.
- External validation: Tosetto A, Testa S, Martinelli I, et al. External validation of the DASH prediction rule: a retrospective cohort study. J Thromb Haemost. 2017;15(10):1963-1970.