---
name: Opiate Conversion Calculator
description: Converts total daily opioid burden (from multiple agents) into morphine milligram equivalents (MME) and calculates equianalgesic doses for a target opioid with incomplete cross-tolerance dose reduction guidance.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR for current opioid orders and dosing history.
outputs:
  - name: source_opioids
    type: string
    description: List of current opioids and their individual daily doses and MME contributions.
  - name: total_daily_mme
    type: float
    description: Total daily morphine milligram equivalent dose across all opioids.
  - name: target_opioid
    type: string
    description: The opioid being converted to.
  - name: target_equianalgesic_dose_mg
    type: float
    description: The equianalgesic total daily dose (mg) of the target opioid before cross-tolerance reduction.
  - name: cross_tolerance_reduced_dose_mg
    type: float
    description: The recommended total daily dose (mg) of the target opioid after applying incomplete cross-tolerance reduction.
  - name: suggested_regimen
    type: string
    description: Specific dosing regimen recommendation for the target opioid formulation.
---

# Opiate Conversion Calculator

## Description
This calculator converts a patient's total daily opioid burden—potentially from multiple short-acting agents—into morphine milligram equivalents (MME) and then calculates an equianalgesic dose for a consolidated target opioid (oral ER or IV continuous infusion). It applies standardized equianalgesic conversion ratios and includes incomplete cross-tolerance dose reduction guidance (typically 25–50%) to reduce the risk of over-sedation and adverse effects when rotating between opioid agents. For IV formulations, it calculates continuous infusion rates and IV PRN bolus dosing.

## Clinical Use Case
- Consolidating a scattered regimen of multiple short-acting opioids into a single long-acting formulation
- Opioid rotation due to inadequate pain control, adverse effects (sedation, constipation, nausea), or tolerability concerns
- Assessing total daily opioid burden and MME-based risk stratification
- Guiding safe dose conversion with cross-tolerance reduction in patients on chronic opioid therapy

## Calculation Steps
1. Query the EHR for the patient's current active opioid orders, including drug name, dose, frequency, and route.
2. For each opioid, calculate the total daily dose (mg) from the once_dose and frequency fields.
3. Convert each opioid's total daily dose to MME using standardized conversion factors:
   - Morphine (oral): 1 mg = 1 MME
   - Oxycodone (oral): 1 mg = 1.5 MME
   - Hydrocodone (oral): 1 mg = 1 MME
   - Tramadol (oral): 1 mg = 0.1 MME (note: tramadol 300 mg oral ≈ 30 mg oral morphine)
   - Codeine (oral): 1 mg = 0.15 MME
   - Fentanyl transdermal: 1 mcg/hr ≈ 2.4 MME/day (i.e., 25 mcg/hr patch ≈ 60 MME/day)
   - Hydromorphone (oral): 1 mg = 4 MME
   - Methadone (oral): dose-dependent conversion (complex; 1 mg = 4–12 MME depending on prior opioid dose)
   - Morphine (IV): 1 mg = 3 MME (10 mg IV morphine ≈ 30 mg oral morphine)
   - Hydromorphone (IV): 1 mg = 20 MME (1.5 mg IV hydromorphone ≈ 30 mg oral morphine)
   - Fentanyl (IV): 1 mg = 300 MME (0.1 mg IV fentanyl ≈ 30 mg oral morphine; 1 mcg IV fentanyl ≈ 0.3 MME)
4. Sum all MME contributions to obtain the total daily MME.
5. Convert the total daily MME to the target opioid's equivalent dose using the inverse of that opioid's MME conversion factor.
6. Apply incomplete cross-tolerance reduction (25–50%):
   - 25% reduction: for patients with well-established tolerance and no significant adverse effects
   - 50% reduction: for patients with significant adverse effects (sedation, respiratory depression risk, elderly, hepatic/renal impairment)
7. For oral ER formulations: round to the nearest available tablet strength and design an appropriate dosing schedule (typically q12h). For IV formulations: calculate continuous infusion rate (mg/hr) and IV PRN bolus dose.
8. Provide a rescue/breakthrough dose recommendation (typically 10–20% of the total daily scheduled opioid dose). For oral: short-acting formulation q4h PRN. For IV: bolus q2h PRN.

## Interpretation
- Opioid conversions are **approximations only**. Wide inter-individual variability exists in opioid metabolism, tolerance, and response.
- **MME ≥ 50 mg/day**: Dose-dependent risk increase for overdose; consider naloxone co-prescribing.
- **MME ≥ 90 mg/day**: Significantly elevated overdose risk; careful reassessment warranted.
- **MME ≥ 200 mg/day**: Avoid if possible; extremely high risk.
- Incomplete cross-tolerance reduction is **mandatory** when rotating between different opioids. Without it, the equianalgesic dose of the new opioid may produce life-threatening respiratory depression.
- For same-opioid conversions (e.g., oxycodone IR → oxycodone ER), a smaller reduction (0–25%) may be appropriate since cross-tolerance is complete within the same agent.
- Titrate to clinical response. Reassess within 24–72 hours after conversion.
- Always prescribe a short-acting rescue dose alongside long-acting formulations.

## How to Run
bash
# Basic: uses active EHR opioid orders to compute MME and convert
python scripts/main.py --patient_id <PATIENT_ID>

# With pre-calculated MME (e.g., from a prior MME calculator run):
python scripts/main.py --patient_id <PATIENT_ID> --baseline_mme 70

# With custom target opioid and reduction percentage (oral ER):
python scripts/main.py --patient_id <PATIENT_ID> --baseline_mme 70 --target_opioid oxycodone --reduction_percent 25

# IV hydromorphone conversion (ICU setting with continuous infusion):
python scripts/main.py --patient_id <PATIENT_ID> --baseline_mme 180 --target_opioid iv_hydromorphone --reduction_percent 25

# IV morphine conversion:
python scripts/main.py --patient_id <PATIENT_ID> --baseline_mme 180 --target_opioid iv_morphine --reduction_percent 25

# IV fentanyl conversion (ICU setting with continuous infusion):
python scripts/main.py --patient_id <PATIENT_ID> --baseline_mme 45 --target_opioid iv_fentanyl --reduction_percent 25


Supported target_opioid values: morphine, oxycodone, hydrocodone, tramadol, codeine, hydromorphone, iv_morphine, iv_hydromorphone, iv_fentanyl

## References
- MDCalc Opioid Dose Calculator (Morphine Milligram Equivalents)
- CDC Guideline for Prescribing Opioids for Chronic Pain (2022, Clinical Practice Guideline)
- Washington State Agency Medical Directors' Group (AMDG) Interagency Guideline on Prescribing Opioids for Pain (2015, updated 2020)
- Pereira J, et al. Equianalgesic Dose Ratios for Opioids: A Critical Review and Proposals for Long-Term Dosing. J Pain Symptom Manage 2001.
- FDA Opioid Conversion Table
