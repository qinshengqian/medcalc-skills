---
name: BMI Calculator (Body Mass Index and BSA)
description: Calculates Body Mass Index (BMI), Body Surface Area (BSA), Ideal Body Weight (IBW), Adjusted Body Weight (AdjBW), Lean Body Weight (LBW), and BMI-for-age percentile for pediatric patients (2-20 years) using CDC LMS parameters.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve height, weight, birth date, and sex from the EHR database.
outputs:
  - name: bmi
    type: float
    description: Body Mass Index in kg/m²
  - name: bmi_classification
    type: string
    description: WHO BMI classification category (adults) or CDC pediatric weight status category (children 2-20 yrs)
  - name: bmi_for_age_percentile
    type: float
    description: BMI-for-age percentile using CDC LMS method (children 2-20 yrs only; null for adults)
  - name: bsa_mosteller
    type: float
    description: Body Surface Area using Mosteller formula in m²
  - name: bsa_dubois
    type: float
    description: Body Surface Area using Du Bois formula in m²
  - name: ibw
    type: float
    description: Ideal Body Weight using Devine formula in kg
  - name: adjusted_bw
    type: float
    description: Adjusted Body Weight in kg (IBW + 0.4 × (Actual Weight - IBW))
  - name: lean_bw
    type: float
    description: Lean Body Weight in kg (IBW + 0.2 × (Actual Weight - IBW))
---

# BMI Calculator (Body Mass Index and BSA)

## Description
This calculator computes key anthropometric measurements from a patient's height and weight, including:
- **BMI (Body Mass Index)**: Weight (kg) / Height (m)² — the standard screening metric for body size classification
- **BMI-for-Age Percentile**: For children aged 2–20 years, calculates age- and sex-specific BMI percentile using CDC LMS parameters — essential for pediatric growth assessment
- **BSA (Body Surface Area)**: Using both Mosteller and Du Bois formulas — critical for drug dosing (e.g., chemotherapy, high-dose antibiotics)
- **IBW (Ideal Body Weight)**: Using the Devine formula — used for tidal volume settings, drug dosing in obese patients
- **Adjusted Body Weight**: IBW + 0.4 × (Actual Weight − IBW) — recommended for weight-based dosing of medications in obese patients
- **Lean Body Weight**: IBW + 0.2 × (Actual Weight − IBW) — an alternative dosing weight for select medications

## Clinical Use Case
- **Pediatric growth assessment**: BMI-for-age percentile replaces raw BMI classification for children 2–20 years, as adult WHO cutoffs are inappropriate for growing children
- **Nutrition planning**: BMI classification (adults) or weight status category (children) guides caloric and protein requirements
- **Medication dosing**: In obese patients, actual body weight may overestimate doses; IBW, AdjBW, or LBW may be more appropriate
- **Fluid management**: BSA and weight-based calculations inform IV fluid and electrolyte replacement
- **Ventilator settings**: IBW is used to set tidal volume (6–8 mL/kg IBW) in mechanically ventilated patients
- **ICP and osmolar calculations**: Proper weight selection is essential for calculating effective osmolality and free water deficits

## Calculation Steps
1. Retrieve the most recent height (cm) and weight (kg) from the `vital_signs` table, and birth date and sex from `patient_information` for the given `patient_id`
2. Calculate age in months from birth_date to the vital_signs measure_time
3. **BMI** = weight_kg / (height_cm / 100)²
4. **BMI-for-Age Percentile** (children 2–20 years only, using CDC LMS method):
   - Look up L, M, S parameters from CDC BMI-for-age tables for the child's sex and age in months
   - Interpolate LMS values between adjacent monthly reference points
   - If BMI ≤ M: z = [((BMI/M)^L) − 1] / (L × S)
   - If BMI > M: z = [ln(BMI/M)] / S
   - Percentile = Φ(z) × 100, where Φ is the standard normal CDF approximated by the rational approximation
5. **BMI Classification**:
   - For children 2–20 years (CDC pediatric weight status):
     - < 5th percentile: Underweight
     - 5th to < 85th percentile: Healthy weight
     - 85th to < 95th percentile: Overweight
     - ≥ 95th percentile: Obese
   - For adults (WHO):
     - < 18.5: Underweight
     - 18.5–24.9: Normal weight
     - 25.0–29.9: Overweight
     - 30.0–34.9: Obesity Class I
     - 35.0–39.9: Obesity Class II
     - ≥ 40.0: Obesity Class III (Morbid Obesity)
6. **BSA (Mosteller)** = √(height_cm × weight_kg / 3600)
7. **BSA (Du Bois)** = 0.007184 × height_cm^0.725 × weight_kg^0.425
8. **IBW (Devine, male)** = 50 + 2.3 × (height_inches − 60)
9. **IBW (Devine, female)** = 45.5 + 2.3 × (height_inches − 60)
10. **Adjusted BW** = IBW + 0.4 × (Actual Weight − IBW)
11. **Lean BW** = IBW + 0.2 × (Actual Weight − IBW)

## Interpretation
- **Pediatric BMI-for-age**: A BMI that appears 'low' by adult standards may be perfectly normal for a child; always use age- and sex-specific percentiles for children 2–20 years
- **BMI ≥ 30** (adults): Patient is obese; consider using IBW or Adjusted BW for medication dosing instead of actual body weight
- **BMI ≥ 40** (adults): Morbid obesity; AdjBW is strongly recommended for most weight-based drug calculations
- **BSA**: Used primarily for chemotherapy dosing and some antibiotic dosing
- **IBW**: Preferred for tidal volume calculation in mechanical ventilation (6 mL/kg IBW for ARDS)
- **Adjusted BW**: Recommended dosing weight for many medications in obese patients (e.g., aminoglycosides, vancomycin)

## How to Run
bash
python "BMI Calculator (Body Mass Index and BSA)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- World Health Organization. BMI Classification. https://www.who.int/europe/news-room/fact-sheets/item/a-healthy-lifestyle---who-recommendations
- CDC BMI-for-Age Growth Charts. https://www.cdc.gov/growthcharts/who_charts.htm
- Kuczmarski RJ et al. CDC Growth Charts: United States. Vital Health Stat. 2000;11(246):1-190.
- Mosteller RD. Simplified calculation of body-surface area. N Engl J Med. 1987;317(17):1098.
- Du Bois D, Du Bois EF. A formula to estimate the approximate surface area if height and weight be known. Arch Intern Med. 1916;17(6):863-871.
- Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.