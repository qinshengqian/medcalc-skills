---
name: CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)
description: Calculates head circumference-for-age percentile for infants under 36 months using CDC/NCHS 2000 Growth Chart LMS parameters, with support for corrected age in premature infants.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
  - name: sex
    type: string
    description: Sex of the infant (Male/Female)
  - name: head_circumference_cm
    type: float
    description: Head circumference in centimeters
  - name: age_months
    type: float
    description: Corrected age in months (chronological age minus prematurity correction if applicable)
outputs:
  - name: z_score
    type: float
    description: Z-score for head circumference-for-age based on CDC LMS parameters
  - name: percentile
    type: float
    description: Head circumference-for-age percentile (0-100) based on CDC/NCHS 2000 Growth Charts
---

# CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)

## Description
This calculator determines the head circumference-for-age percentile for infants from birth to 36 months using the CDC/NCHS 2000 Growth Chart LMS (Lambda-Mu-Sigma) parameters. It supports corrected age calculation for premature infants, which is essential for accurate growth assessment in the preterm population.

## Clinical Use Case
Pediatricians and clinicians use this calculator during well-child visits to assess whether an infant's head circumference is tracking appropriately relative to population norms. For premature infants (born <37 weeks gestation), corrected age should be used instead of chronological age until the child is approximately 2-3 years old. Head circumference is a critical indicator of brain growth and neurodevelopment; deviations may signal microcephaly or macrocephaly requiring further evaluation.

## Calculation Steps

### Step 1: Determine Corrected Age
- Calculate chronological age: difference between measurement date and birth date
- If premature (born before EDD), subtract the prematurity correction (EDD - DOB) from chronological age
- Corrected age (months) = Chronological age (months) - Prematurity correction (months)

### Step 2: Retrieve LMS Parameters
- Look up or interpolate the CDC 2000 LMS parameters for the infant's sex and corrected age:
  - **L** (Box-Cox power)
  - **M** (median)
  - **S** (coefficient of variation)

### Step 3: Calculate Z-Score
Using the LMS method:
- If L ≠ 0: Z = [(X/M)^L - 1] / (L × S)
- If L = 0: Z = ln(X/M) / S

Where X = measured head circumference in cm

### Step 4: Convert Z-Score to Percentile
- Percentile = Φ(Z) × 100, where Φ is the standard normal cumulative distribution function

## Interpretation
- **<3rd percentile**: Microcephaly; warrants further neurodevelopmental evaluation
- **3rd-97th percentile**: Normal head circumference
- **≥97th percentile**: Macrocephaly; warrants further evaluation

At the extremes (>97th percentile or <3rd percentile), small differences in percentiles represent clinically important differences. At these extremes, the Z-score is a more precise reflection of how far the measurement deviates from the mean.

For premature infants, corrected age percentiles provide a more accurate assessment of head growth trajectory. By age 2-3 years, most preterm children catch up, and corrected age adjustments become less critical.

## References
1. CDC Growth Charts: United States, 2000. National Center for Health Statistics.
2. Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
3. Cole TJ. The LMS method for constructing normalized growth standards. Eur J Clin Nutr. 1990;44(1):45-60.
4. CDC Head circumference-for-age LMS data files: https://www.cdc.gov/growthcharts/data/zscore/hcageinf.xls

## How to Run
bash
python "CDC-NCHS Infant Head Circumference for Age Percentiles/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR for patient demographics (sex, birth_date) and medical history (EDD for prematurity correction)
2. Retrieve head circumference measurements (from vital signs or clinical data)
3. Calculate corrected age if the infant was premature
4. Interpolate CDC LMS parameters for the corrected age
5. Compute the Z-score and percentile for head circumference-for-age
6. Output the results