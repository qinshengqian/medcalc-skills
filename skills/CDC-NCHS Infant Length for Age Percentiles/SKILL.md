---
name: CDC/NCHS Infant Length for Age Percentiles (<36 months)
description: Calculates length-for-age percentile for infants under 36 months using CDC/NCHS 2000 Growth Chart LMS parameters, with support for corrected age in premature infants.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
  - name: sex
    type: string
    description: Sex of the infant (Male/Female)
  - name: length_cm
    type: float
    description: Recumbent length in centimeters
  - name: age_months
    type: float
    description: Corrected age in months (chronological age minus prematurity correction if applicable)
outputs:
  - name: z_score
    type: float
    description: Z-score for length-for-age based on CDC LMS parameters
  - name: percentile
    type: float
    description: Length-for-age percentile (0-100) based on CDC/NCHS 2000 Growth Charts
---

# CDC/NCHS Infant Length for Age Percentiles (<36 months)

## Description
This calculator determines the length-for-age percentile for infants from birth to 36 months using the CDC/NCHS 2000 Growth Chart LMS (Lambda-Mu-Sigma) parameters. It supports corrected age calculation for premature infants, which is essential for accurate growth assessment in the preterm population.

## Clinical Use Case
Pediatricians and clinicians use this calculator during well-child visits to assess whether an infant's linear growth is tracking appropriately relative to population norms. For premature infants (born <37 weeks gestation), corrected age should be used instead of chronological age until the child is approximately 2-3 years old, as premature infants typically lag behind term peers when measured by chronological age.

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

Where X = measured length in cm

### Step 4: Convert Z-Score to Percentile
- Percentile = Φ(Z) × 100, where Φ is the standard normal cumulative distribution function

## Interpretation
- **<3rd percentile**: May indicate growth faltering; warrants further evaluation
- **3rd-5th percentile**: Borderline; monitor closely
- **5th-85th percentile**: Normal range
- **85th-95th percentile**: Above average
- **>95th percentile**: May indicate excessive linear growth

For premature infants, corrected age percentiles provide a more accurate assessment of growth trajectory. By age 2-3 years, most preterm children catch up, and corrected age adjustments become less critical.

## References
1. CDC Growth Charts: United States, 2000. National Center for Health Statistics.
2. Kuczmarski RJ, Ogden CL, Guo SS, et al. CDC Growth Charts for the United States: Methods and Development. Vital Health Stat 11. 2002;(246):1-190.
3. Cole TJ. The LMS method for constructing normalized growth standards. Eur J Clin Nutr. 1990;44(1):45-60.

## How to Run
bash
python "CDC-NCHS Infant Length for Age Percentiles/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR for patient demographics (sex, birth_date) and medical history (EDD for prematurity correction)
2. Query vital signs for length measurements and measurement dates
3. Calculate corrected age if the infant was premature
4. Interpolate CDC LMS parameters for the corrected age
5. Compute the Z-score and percentile for length-for-age
6. Output the results