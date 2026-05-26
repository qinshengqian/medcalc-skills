---
name: Shock Index, Pediatric Age-Adjusted (SIPA)
description: Calculates the shock index (heart rate / systolic blood pressure) adjusted for pediatric age-specific thresholds to predict mortality and identify occult shock in children with blunt trauma.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data (age, heart rate, systolic blood pressure)
outputs:
  - name: sipa_value
    type: float
    description: The calculated Shock Index value (HR / SBP)
  - name: age_adjusted_threshold
    type: float
    description: The age-specific SIPA threshold (1.2 for ages 1-6, 1.0 for ages 6-12, 0.9 for ages >12)
  - name: interpretation
    type: string
    description: Whether the SIPA is Elevated or Normal relative to the age-adjusted threshold
---

# Shock Index, Pediatric Age-Adjusted (SIPA)

## Description
The Shock Index, Pediatric Age-Adjusted (SIPA) is a validated tool that calculates the ratio of heart rate to systolic blood pressure, interpreted against age-specific normal thresholds. It is used to identify pediatric blunt trauma patients at risk for occult shock, morbidity, and mortality. SIPA is superior to age-adjusted hypotension alone for identifying injured children who may require emergency interventions.

## Clinical Use Case
- Pediatric blunt trauma patients aged 4–16 years
- Early identification of occult hypovolemic/hemorrhagic shock before hypotension becomes apparent
- Triage decision support for transfer to higher level of care
- Complements other severity scores (e.g., PEWS) in assessing overall deterioration risk

## Calculation Steps
1. **Obtain patient age** from visit_inpatient (patient_age, patient_age_unit)
2. **Obtain maximum heart rate** from vital_signs table
3. **Obtain minimum systolic blood pressure** from vital_signs table
4. **Calculate SIPA** = Heart Rate (max) / Systolic BP (min)
5. **Determine age-adjusted threshold**:
   - Ages 1–6 years: threshold = 1.2
   - Ages 6–12 years: threshold = 1.0
   - Ages >12 years: threshold = 0.9
6. **Interpret**: SIPA > threshold = Elevated (indicating high risk for occult shock)

## Interpretation
- **Elevated SIPA**: The patient's hemodynamic profile suggests early compensatory shock physiology. Children compensate more readily than adults, so hypotension is often a late finding. An elevated SIPA warrants:
  - Immediate resuscitation bay evaluation
  - Aggressive fluid resuscitation
  - Consideration of blood product administration
  - Evaluation for occult hemorrhage
  - Consideration of transfer to higher level of care
- **Normal SIPA**: Hemodynamic profile does not currently exceed age-adjusted shock index threshold, but clinical context and serial reassessments remain essential.

## References
- Acker SN, et al. Pediatric specific shock index accurately identifies severely injured children. J Pediatr Surg. 2015;50(2):331-334.
- Acker SN, et al. Shock index, pediatric age-adjusted (SIPA) is more accurate than age-adjusted hypotension for trauma team activation. Surgery. 2017;161(3):803-807.
- Huang KC, et al. Shock Index, Pediatric Age-Adjusted Predicts Morbidity and Mortality in Critically Injured Children. J Am Coll Surg. 2021;233(5):611-618.

## How to Run
bash
python "Shock Index, Pediatric Age-Adjusted (SIPA)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Shock Index, Pediatric Age-Adjusted (SIPA)/scripts/main.py" --patient_id P000862_62abe61a
