---
name: Maternal blood volume estimator
description: Estimates maternal circulating blood volume after 34 weeks gestation using height, weight, and gestational age, based on a validated peripartum formula.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: estimated_blood_volume_ml
    type: float
    description: Estimated maternal blood volume in milliliters
---

# Maternal Blood Volume Estimator

## Description
A calculator to estimate maternal circulating blood volume after 34 weeks of gestation. Accurate estimation of peripartum blood volume is essential for interpreting hemorrhage severity, guiding resuscitation, and setting appropriate transfusion thresholds.

## Clinical Use Case
- Anticipating transfusion needs during delivery, especially in post-term or high-risk pregnancies
- Assessing hemorrhage risk and guiding blood product availability
- Informing anesthesia and obstetric teams for peripartum planning
- Not recommended for BMI > 50

## Calculation Steps
1. Retrieve patient height (cm) and weight (kg) from vital_signs table
2. Retrieve gestational age from examination reports or accepted EDD
3. Convert height to inches: height_in = height_cm / 2.54
4. Convert weight to pounds: weight_lb = weight_kg * 2.20462
5. Calculate estimated blood volume using the formula:
   - Blood Volume (mL) = 0.75 × [(height_in × 50) + (weight_lb × 25)]
6. Report the result in mL

## Interpretation
- Typical maternal blood volume at term ranges from approximately 4500–6500 mL depending on body size
- Higher body weight contributes to higher estimated volume, but the relationship is nonlinear in obesity
- This estimate helps contextualize blood loss; e.g., a 1000 mL loss represents ~16.6% of a 6032 mL blood volume
- In obese patients, linear formulas may overestimate blood volume; the nonlinear approach by Kennedy et al. (2022) provides improved accuracy

## How to Run
bash
python "Maternal blood volume estimator/scripts/main.py" --patient_id <PATIENT_ID>
python "Maternal blood volume estimator/scripts/main.py" --patient_id <PATIENT_ID> --reference_date 2025-12-17


The `--reference_date` argument (YYYY-MM-DD) is optional and defaults to today. Use it to calculate gestational age as of a specific clinical encounter date.

## References
1. Kennedy H, Haynes SL, Shelton CL. Maternal body weight and estimated circulating blood volume: a review and practical nonlinear approach. Br J Anaesth. 2022 Nov;129(5):716-725. doi: 10.1016/j.bja.2022.08.011.
2. Stafford I, Dildy GA, Clark SL, Belfort MA. Visually estimated and calculated blood loss in vaginal and cesarean delivery. Am J Obstet Gynecol. 2008;199(5):519.e1-519.e7.
3. Medscape/QxMD Maternal Blood Volume Estimator (Calculator #887)