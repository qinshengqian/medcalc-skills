---
name: Ideal Body Weight and Adjusted Body Weight
description: Calculates Ideal Body Weight (IBW) using the Devine formula and Adjusted Body Weight (AdjBW) for patients whose actual weight exceeds 30% above IBW. Critical for renal function estimation (e.g., Cockcroft-Gault CrCl) and chemotherapy dosing in obese patients.
inputs:
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: actual_weight_kg
    type: float
    description: Patient actual body weight in kilograms
outputs:
  - name: ibw_kg
    type: float
    description: Ideal Body Weight in kilograms
  - name: is_over_130_percent_ibw
    type: boolean
    description: Whether actual weight exceeds 130% of IBW
  - name: adjusted_bw_kg
    type: float
    description: Adjusted Body Weight in kilograms (only meaningful if actual weight > 130% IBW)
  - name: recommended_weight
    type: string
    description: Recommended weight to use for clinical calculations (IBW, AdjBW, or Actual)
---

# Ideal Body Weight and Adjusted Body Weight

## Description
This calculator determines the Ideal Body Weight (IBW) using the Devine formula and computes the Adjusted Body Weight (AdjBW) when a patient's actual body weight exceeds 130% of their IBW. These weight metrics are essential for accurate renal function estimation (e.g., Cockcroft-Gault creatinine clearance) and chemotherapy dosing, particularly in patients with obesity and renal impairment.

## Clinical Use Case
- **Pre-chemotherapy evaluation**: Carboplatin dosing is based on AUC and GFR (Calvert formula), which relies on accurate CrCl estimation. Using actual body weight in obese patients overestimates CrCl, potentially leading to overdosing.
- **Renal function estimation**: Cockcroft-Gault equation requires appropriate weight input. For patients >130% of IBW, AdjBW should be used.
- **CKD patients with obesity**: Prevents overestimation of renal clearance that could result in toxic drug levels.

## Calculation Steps

### Step 1: Convert Height to Inches
- height_in = height_cm / 2.54

### Step 2: Calculate Ideal Body Weight (Devine Formula)
- **Males:** IBW (kg) = 50 + 2.3 × (height_in - 60)
- **Females:** IBW (kg) = 45.5 + 2.3 × (height_in - 60)
- Note: If height_in ≤ 60, the formula still applies (the result will be lower)

### Step 3: Determine if Actual Weight Exceeds 130% of IBW
- threshold = 1.3 × IBW
- If actual_weight > threshold → patient is considered obese for dosing purposes

### Step 4: Calculate Adjusted Body Weight (if applicable)
- AdjBW = IBW + 0.4 × (Actual Weight - IBW)
- This formula uses a 40% correction factor, giving partial credit for excess weight

### Step 5: Determine Recommended Weight
- If actual_weight ≤ 130% of IBW → Use Actual Weight
- If actual_weight > 130% of IBW → Use Adjusted Body Weight

## Interpretation
- **IBW**: The theoretical "ideal" weight for a patient based on height and gender. Used as the sole weight in lean patients.
- **AdjBW**: A compromise between actual and ideal weight for obese patients. The 0.4 factor accounts for the fact that not all excess weight is adipose (some is lean mass) but not all adipose tissue is metabolically active for drug clearance.
- **Clinical significance**: For this patient (obese with CKD), using AdjBW for Cockcroft-Gault CrCl will provide a more conservative and safer renal function estimate, preventing carboplatin overdosing.

## References
1. Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.
2. Pai MP, Paloucek FP. The origin of the "ideal" body weight equations. Ann Pharmacother. 2000;34(9):1066-1069.
3. AACE/ACE Obesity Guidelines. Endocr Pract. 2016;22(Suppl 3):1-203.
4. Gurney H. Dose calculation of anticancer drugs: a review of the current practice and introduction of an alternative. J Clin Oncol. 1996;14(9):2590-2611.

## How to Run
bash
python "Ideal Body Weight and Adjusted Body Weight/scripts/main.py" --patient_id <PATIENT_ID>
