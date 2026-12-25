---
name: PSA Doubling Time (PSADT) Calculator
description: Calculates PSA Doubling Time using log-linear regression of serial PSA measurements to assess prostate cancer kinetics and BPH progression.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve PSA values from the EHR database
outputs:
  - name: psadt_months
    type: float
    description: PSA Doubling Time in months
  - name: psadt_years
    type: float
    description: PSA Doubling Time in years
  - name: psa_velocity
    type: float
    description: PSA velocity in ng/mL/year (linear rate of change)
  - name: regression_slope
    type: float
    description: Slope of ln(PSA) vs time regression (per year)
  - name: r_squared
    type: float
    description: R-squared of the log-linear regression fit
---

# PSA Doubling Time (PSADT) Calculator

## Description
Calculates the PSA Doubling Time (PSADT) from serial PSA measurements using the standard log-linear regression method. PSADT quantifies the exponential rate of PSA rise and is a key metric in prostate cancer management and BPH progression assessment.

## Clinical Use Case
- **Active surveillance for prostate cancer**: PSADT helps determine whether cancer remains indolent or shows aggressive kinetics. PSADT < 3 years is a common trigger for reclassification and consideration of definitive treatment.
- **BPH management**: PSA rise rate helps assess BPH progression risk and informs decisions about medical vs. procedural interventions.
- **Post-treatment monitoring**: Rising PSA after radical prostatectomy or radiation may indicate recurrence; PSADT helps characterize the tempo of recurrence.

## Calculation Steps
1. Retrieve all serial PSA (Total) values with dates from the laboratory_result table for the given patient.
2. Calculate time elapsed (in months) from the first measurement for each data point.
3. Compute the natural logarithm of each PSA value: ln(PSA).
4. Perform linear regression of ln(PSA) vs. time (months).
5. Calculate PSADT = ln(2) / slope, where slope is the regression coefficient from step 4.
6. Calculate PSA Velocity as the linear rate of change: (PSA_last - PSA_first) / time_elapsed_in_years.
7. Report PSADT in both months and years, along with R-squared for goodness of fit.

## Interpretation
| PSADT | Clinical Significance |
|-------|----------------------|
| > 10 years | Very slow rise; consistent with indolent disease or benign BPH progression |
| 3–10 years | Moderate rise; requires ongoing monitoring; may continue active surveillance if other parameters stable |
| < 3 years | Rapid rise; concerning for aggressive biology; often triggers intervention even in active surveillance |
| < 1 year | Very rapid rise; strongly suggests aggressive disease; urgent re-evaluation warranted |

**Note**: PSADT should be interpreted alongside PSA velocity, absolute PSA level, Gleason score, clinical stage, and imaging findings. A minimum of 3 PSA values over at least 6–12 months is recommended for reliable PSADT estimation.

## How to Run
bash
python "PSA Doubling Time Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Pound CR, Partin AW, Epstein JI, Walsh PC. Prostate-specific antigen after anatomic radical retropubic prostatectomy. Urol Clin North Am. 1997;24(2):295-306.
2. Patel A, Dorey F, Franklin J, deKernion JB. Recurrence patterns after radical retropubic prostatectomy: clinical usefulness of prostate specific antigen doubling times and log slope prostate specific antigen. J Urol. 1997;158(4):1441-1445.
3. Freedland SJ, Humphreys EB, Mangold LA, et al. Risk of prostate cancer-specific mortality following biochemical recurrence after radical prostatectomy. JAMA. 2005;294(4):433-439.
4. Vickers AJ, Till C, Tangen CM, Lilja H, Thompson IM. An evaluation of PSA velocity as a predictor of prostate cancer in men with PSA levels of 2-4 ng/mL. J Natl Cancer Inst. 2011;103(7):573-575.
