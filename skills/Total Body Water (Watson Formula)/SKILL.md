---
name: Total Body Water (Watson Formula)
description: Calculates Total Body Water (TBW) using the Watson formula, which estimates the volume of body water based on age, sex, height, and weight.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve demographics and anthropometric data from the EHR
outputs:
  - name: tbw_liters
    type: float
    description: Estimated Total Body Water in liters
  - name: tbw_percentage
    type: float
    description: Total Body Water as a percentage of total body weight
---

# Total Body Water (Watson Formula)

## Description
The Watson formula estimates Total Body Water (TBW), which represents the total volume of water in the body. This is clinically important for dosing hydrophilic (water-soluble) drugs such as vancomycin and aminoglycosides, which distribute primarily into body water rather than adipose tissue.

## Clinical Use Case
- Dosing of hydrophilic (water-soluble) medications in obese patients
- Assessing volume of distribution for antibiotics (e.g., vancomycin, aminoglycosides)
- Evaluating whether adjusted body weight is appropriate for drug dosing
- Fluid management in critically ill patients

## Calculation Steps

### For Males:
TBW (L) = 2.447 - (0.09156 × Age) + (0.1074 × Height_cm) + (0.3362 × Weight_kg)

### For Females:
TBW (L) = -2.097 + (0.1069 × Height_cm) + (0.2466 × Weight_kg)

### TBW as Percentage of Body Weight:
TBW% = (TBW_L / Weight_kg) × 100

Note: In obese patients, TBW as a percentage of total body weight is typically lower than in non-obese patients (approximately 45-50% vs. 55-60% in males), as adipose tissue contains less water (~10-20%) than lean tissue (~70-75%).

## Interpretation
- Normal TBW is approximately 55-60% of body weight in adult males and 50-55% in adult females
- In obese patients, the TBW percentage decreases because adipose tissue has lower water content
- For hydrophilic drug dosing, the TBW estimate helps validate whether adjusted body weight (AdjBW) is appropriate
- If TBW% is significantly lower than normal (e.g., <50% in males), it suggests that actual body weight would overestimate volume of distribution for hydrophilic drugs

## References
- Watson PE, Watson ID, Batt RD. Total body water volumes for adult males and females estimated from simple anthropometric measurements. Am J Clin Nutr. 1980;33(1):27-39.
- Cheymol G. Effects of obesity on pharmacokinetics: implications for drug therapy. Clin Pharmacokinet. 2000;38(3):215-231.

## How to Run
bash
python "Total Body Water (Watson Formula)/scripts/main.py" --patient_id <PATIENT_ID>
