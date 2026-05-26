---
name: Pregnancy Due Dates Calculator
description: Calculates estimated due date (EDD) and gestational age based on LMP, cycle length, and first-trimester ultrasound dating using ACOG guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient ID used to look up LMP, cycle length, and ultrasound data from the EHR
  - name: lmp
    type: string
    description: Last menstrual period date in YYYY-MM-DD format (overrides EHR value)
  - name: cycle_length
    type: integer
    description: Menstrual cycle length in days (overrides EHR value)
  - name: reference_date
    type: string
    description: Reference date for gestational age calculation in YYYY-MM-DD format (defaults to admission date or today)
outputs:
  - name: dating_method
    type: string
    description: The dating method used (lmp, ultrasound, or unknown)
  - name: edd
    type: string
    description: Estimated due date based on best available dating (YYYY-MM-DD)
  - name: gestational_age_weeks_days
    type: string
    description: Gestational age in weeks and days format (e.g., 39w1d)
  - name: gestational_age_days
    type: integer
    description: Gestational age in total days
---

# Pregnancy Due Dates Calculator

## Description
This calculator computes the estimated due date (EDD) and gestational age for a pregnancy based on the best available dating method. It considers both LMP-based dating (using Naegele's rule with cycle length adjustment) and ultrasound-based dating, selecting the most appropriate method per ACOG Practice Bulletin No. 700 guidelines.

## Clinical Use Case
Used in obstetric care to determine the estimated due date and current gestational age. This is essential for timing of prenatal screenings, induction planning, assessing gestational age-appropriate fetal growth, and making delivery decisions. The calculator resolves discrepancies between LMP and ultrasound dating according to ACOG guidelines.

## Calculation Steps
1. Retrieve the patient's LMP, cycle length, and ultrasound data from the EHR
2. If LMP is available:
   - Calculate the standard EDD using Naegele's rule: EDD = LMP + 280 days (assumes 28-day cycle)
   - Adjust EDD for actual cycle length: EDD_adjusted = LMP + 280 + (cycle_length - 28) days
3. If ultrasound data is available:
   - Parse the gestational age measured at the ultrasound exam
   - Calculate the effective LMP from ultrasound: effective_LMP = US_date - GA_in_days
   - Calculate EDD from ultrasound: EDD = effective_LMP + 280 days
4. Determine best dating method per ACOG guidelines:
   - If LMP is uncertain (irregular cycles) → use ultrasound dating
   - First-trimester US (≤13 6/7 weeks): re-date if discrepancy from LMP > 7 days
   - Second-trimester US (14 0/7 to 27 6/7 weeks): re-date if discrepancy from LMP > 14 days
   - Third-trimester US (≥28 weeks): generally should not re-date
5. Calculate gestational age from the effective LMP (best dating) to the reference date
6. Express gestational age in weeks and days

## Interpretation
- The adjusted EDD accounts for the fact that ovulation typically occurs 14 days before the next menstrual period
- Each additional day of cycle length beyond 28 shifts the EDD by 1 day later
- When LMP is unreliable (irregular cycles), ultrasound dating takes precedence
- First-trimester ultrasound is the most accurate method for dating
- A discrepancy >7 days between LMP and first-trimester US favors ultrasound dating
- The final dating method is selected based on ACOG Practice Bulletin No. 700

## How to Run
bash
python "Pregnancy Due Dates Calculator/scripts/main.py" --patient_id <PATIENT_ID> [--lmp YYYY-MM-DD] [--cycle_length N] [--reference_date YYYY-MM-DD] [--us_date YYYY-MM-DD] [--us_ga GESTATIONAL_AGE]

- `--patient_id` (required): The patient ID to look up in the EHR
- `--lmp` (optional): Last menstrual period date in YYYY-MM-DD format. Use when the EHR does not contain a parseable LMP or when a specific LMP should be used instead of the EHR value.
- `--cycle_length` (optional): Menstrual cycle length in days. Overrides the EHR value if provided.
- `--reference_date` (optional): Reference date for gestational age calculation in YYYY-MM-DD format. Defaults to the admission date from the EHR, or today if unavailable.
- `--us_date` (optional): Date of the first/second-trimester dating ultrasound in YYYY-MM-DD format. Use when a dating ultrasound is not available in the EHR but is known from clinical history.
- `--us_ga` (optional): Gestational age at the time of the dating ultrasound (e.g., '11w2d' or '11 weeks 2 days'). Must be used together with --us_date.


## References
- Naegele's Rule for estimated due date calculation
- ACOG Practice Bulletin No. 700: Methods for Estimating the Due Date
- MDCalc Pregnancy Due Dates Calculator
