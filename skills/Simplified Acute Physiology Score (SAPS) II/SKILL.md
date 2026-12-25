---
name: Simplified Acute Physiology Score (SAPS) II
description: Estimates in-hospital mortality probability for ICU patients based on 17 physiological variables, chronic health status, and admission type.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: saps_ii_score
    type: integer
    description: Total SAPS II score (sum of all variable points)
  - name: mortality_probability
    type: float
    description: Predicted in-hospital mortality probability (0-100%)
---

# Simplified Acute Physiology Score (SAPS) II

## Description
The SAPS II is a severity of illness scoring system developed from a large multinational cohort of ICU patients. It uses 17 physiological variables measured within the first 24 hours of ICU admission, along with chronic health status and admission type, to estimate the probability of in-hospital mortality.

## Clinical Use Case
- Used for ICU patients on admission to estimate mortality risk
- Helps guide prognostic discussions with families
- Useful for benchmarking ICU performance and quality improvement
- Comparable to APACHE II but uses different variable set

## Calculation Steps
1. **Age** (years): <40→0; 40-59→7; 60-69→12; 70-74→15; 75-79→16; ≥80→18
2. **Heart rate** (worst in 24h): <40→11; 40-69→2; 70-119→0; 120-159→4; ≥160→7 (if both cardiac arrest and extreme tachycardia, assign 11)
3. **Systolic BP** (worst in 24h, mmHg): <70→13; 70-99→5; 100-199→0; ≥200→2
4. **Temperature** ≥39°C: No→0; Yes→3
5. **GCS** (lowest in 24h, pre-sedation): 14-15→0; 11-13→5; 9-10→7; 6-8→13; <6→26
6. **PaO₂/FiO₂** (if on MV/CPAP, lowest in 24h): <100→11; 100-199→9; ≥200→6; Not on MV→0
7. **BUN** (mg/dL): <28→0; 28-83→6; ≥84→10
8. **Urine output** (mL/day): <500→11; 500-999→4; ≥1000→0
9. **Sodium** (mEq/L): <125→5; 125-144→0; ≥145→1
10. **Potassium** (mEq/L): <3.0→3; 3.0-4.9→0; ≥5.0→3
11. **Bicarbonate** (mEq/L, lowest): <15→6; 15-19→3; ≥20→0
12. **Bilirubin** (mg/dL, highest): <4.0→0; 4.0-5.9→4; ≥6.0→9
13. **WBC** (×10³/mm³): <1.0→12; 1.0-19.9→0; ≥20.0→3
14. **Chronic disease**: None→0; Metastatic cancer→9; Hematologic malignancy→10; AIDS→17
15. **Admission type**: Scheduled surgical→0; Medical→6; Unscheduled surgical→8

### Mortality Calculation
Logit = -7.7631 + 0.1074 × (SAPS II score)

Mortality probability = e^logit / (1 + e^logit)

> **Note:** The original Le Gall 1993 formula has been shown to systematically underestimate mortality in modern ICU populations. Recalibrated models (e.g., Le Gall 2005: logit = -6.4151 + 0.1193 × SAPS II) yield higher and arguably more accurate estimates. For a score of 51, the original formula predicts ~9%, while the recalibrated formula predicts ~42%, which better reflects contemporary outcomes for patients with severe sepsis/ARDS.

## Interpretation
- Higher scores indicate greater severity of illness and higher predicted mortality
- Score ranges from 0 to 163 (theoretical maximum)
- Common thresholds:
  - 0-29: Low risk (<10% mortality)
  - 30-39: Moderate risk (10-20% mortality)
  - 40-59: High risk (20-50% mortality)
  - ≥60: Very high risk (>50% mortality)
- The predicted mortality is derived from the original Le Gall et al. (1993) logistic regression equation

## References
- Le Gall JR, Lemeshow S, Saulnier F. A new Simplified Acute Physiology Score (SAPS II) based on a European/North American multicenter study. JAMA. 1993;270(24):2957-2963.
- Le Gall JR, et al. Mortality prediction using SAPS II: an update for French ICUs. Crit Care. 2005;9(6):R645-R652.

## How to Run
bash
python "Simplified Acute Physiology Score (SAPS) II/scripts/main.py" --patient_id <PATIENT_ID>
