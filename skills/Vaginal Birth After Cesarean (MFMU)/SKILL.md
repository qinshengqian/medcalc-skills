---
name: Vaginal Birth After Cesarean (MFMU)
description: Predicts the probability of successful vaginal birth after cesarean (VBAC) delivery using the MFMU regression model (Grobman et al., 2007).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: vbac_probability
    type: float
    description: Estimated probability of successful vaginal birth after cesarean (0-100%)
  - name: bmi
    type: float
    description: Pre-pregnancy BMI calculated from height and weight (kg/m²)
  - name: risk_factors
    type: string
    description: Summary of risk factors identified from patient data
---

# Vaginal Birth After Cesarean (MFMU)

## Description
The MFMU VBAC calculator predicts the likelihood of a successful vaginal birth after cesarean delivery using the revised race-neutral regression model from Grobman et al. (2021). This model incorporates maternal age, height (inches), BMI, prior vaginal delivery history, arrest disorder in prior cesarean, and treated chronic hypertension. The 2021 revision removed race/ethnicity as a predictor to eliminate health disparities while maintaining comparable predictive accuracy.

## Clinical Use Case
This calculator is used when counseling patients with a prior cesarean delivery who are considering a trial of labor after cesarean (TOLAC). It provides an evidence-based estimate of the probability of achieving a successful vaginal birth, which aids shared decision-making about whether to attempt TOLAC or schedule a repeat cesarean delivery.

## Calculation Steps
1. **Extract patient data from EHR**: Query patient_information, vital_signs, and admission_record tables for the patient.
2. **Identify model inputs**:
   - Maternal age (from visit_inpatient.patient_age or examination_report.patient_age)
   - Pre-pregnancy weight and height (from vital_signs) → calculate BMI
   - Prior vaginal delivery history (from admission_record.marital_obstetrical_history)
   - Arrest disorder in prior cesarean (from admission_record.past_medical_history)
   - Treated chronic hypertension (from admission_record.past_medical_history)
3. **Calculate BMI**: BMI = weight (kg) / [height (m)]²
4. **Compute linear predictor (log odds)** using regression coefficients (2021 race-neutral revised MFMU model):
   - Intercept: +1.472
   - Age (years): −0.017 × age
   - BMI (kg/m²): −0.027 × BMI
   - Height (inches): +0.025 × height_in
   - No prior vaginal delivery: −0.480 (if no prior vaginal delivery)
   - Arrest disorder in prior CD: −0.792 (if yes)
   - Treated chronic hypertension: −0.422 (if yes)
5. **Convert to probability**: P(VBAC) = 1 / (1 + e^(−linear_predictor))

## Interpretation
- **≥ 60%**: Favorable candidate for TOLAC; shared decision-making supports trial of labor
- **40–60%**: Intermediate probability; thorough counseling required; individual factors weigh heavily
- **< 40%**: Lower probability of success; repeat cesarean may be more appropriate, but TOLAC not contraindicated
- The calculator does not account for cervical exam findings at admission or indication for current delivery; clinical judgment remains essential

## How to Run
bash
python "Vaginal Birth After Cesarean (MFMU)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Grobman WA, et al. A multivariable model to predict the probability of vaginal birth after cesarean delivery. Am J Obstet Gynecol. 2007;197(5):495.e1-495.e7.
- Grobman WA, et al. Revision of VBAC calculator: elimination of race and ethnicity as predictors for vaginal birth after cesarean delivery. Am J Obstet Gynecol. 2021;225(5):559.e1-559.e7.
- MFMU Network VBAC Calculator: https://mfmunetwork.bsc.gwu.edu/web/mfmunetwork/vaginal-birth-after-cesarean-calculator
- MD Calc implementation: https://www.mdcalc.com/calc/10433/vaginal-birth-after-cesarean-vbac