---
name: Killip Classification for Heart Failure
description: Classifies heart failure severity in acute myocardial infarction patients based on clinical signs of pulmonary congestion and cardiogenic shock
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: killip_class
    type: integer
    description: Killip class (I, II, III, or IV)
  - name: killip_description
    type: string
    description: Description of the Killip class
  - name: mortality_rate
    type: string
    description: Approximate in-hospital mortality rate associated with the Killip class
---

# Killip Classification for Heart Failure

## Description
The Killip Classification is a clinical scoring system used to stratify the severity of heart failure in patients presenting with acute myocardial infarction (AMI). It was originally developed by Killip and Kimball in 1967 and remains widely used for prognostication and risk stratification.

## Clinical Use Case
This classification is applied at the time of initial presentation in patients with acute MI to:
- Assess the degree of cardiac compromise
- Estimate in-hospital mortality risk
- Guide the intensity of monitoring and treatment
- Determine the appropriate level of care (e.g., ICU vs. step-down unit)

## Classification Criteria

| Killip Class | Criteria | In-Hospital Mortality (approx.) |
|---|---|---|
| I | No heart failure: No rales, no S3 gallop | ~6% |
| II | Heart failure: Rales/crackles, S3 gallop, elevated JVP, but NO pulmonary edema | ~17% |
| III | Severe heart failure: Acute pulmonary edema (widespread rales, rales >50% of lung fields) | ~38% |
| IV | Cardiogenic shock: Hypotension (SBP <90 mmHg), peripheral vasoconstriction, cool extremities, oliguria | ~67% |

## Calculation Steps
1. Retrieve the patient's admission physical examination findings from the EHR.
2. Search for key clinical indicators:
   - **Rales/crackles**: Presence and extent (basilar vs. widespread)
   - **S3 gallop**: Presence or absence
   - **Elevated JVP**: Presence or absence
   - **Pulmonary edema**: Frank pulmonary edema on exam or imaging
   - **Cardiogenic shock signs**: Hypotension (SBP <90), cool extremities, peripheral vasoconstriction, oliguria
3. Apply the classification hierarchy (evaluating from most severe to least severe):
   - If signs of cardiogenic shock present → Killip IV
   - If acute pulmonary edema present → Killip III
   - If rales, S3, or elevated JVP present (without pulmonary edema or shock) → Killip II
   - If no signs of heart failure → Killip I

## Interpretation
- **Killip I**: No evidence of heart failure. Lowest risk. Standard ACS monitoring.
- **Killip II**: Mild-moderate heart failure. Increased risk requiring close monitoring. Consider early invasive strategy and heart failure therapy.
- **Killip III**: Severe heart failure with pulmonary edema. High mortality risk. Requires ICU-level care, aggressive diuresis, and hemodynamic support.
- **Killip IV**: Cardiogenic shock. Extremely high mortality. Requires emergent intervention, possible mechanical support.

## References
- Killip T III, Kimball JT. Treatment of myocardial infarction in a coronary care unit: a two year experience with 250 patients. Am J Cardiol. 1967;20(4):457-464.
- Morrow DA, et al. Cardiogenic shock. In: Braunwald's Heart Disease. 12th ed.

## How to Run
bash
python "Killip Classification for Heart Failure/scripts/main.py" --patient_id <PATIENT_ID>
