---
name: Fatty Liver Index
description: Estimates the probability of hepatic steatosis (fatty liver) using BMI, waist circumference, triglycerides, and GGT
inputs:
  - name: bmi
    type: float
    description: Body Mass Index in kg/m²
  - name: waist_circumference
    type: float
    description: Waist circumference in cm
  - name: triglycerides
    type: float
    description: Fasting triglycerides in mg/dL
  - name: ggt
    type: float
    description: Gamma-Glutamyl Transferase in U/L
outputs:
  - name: fli
    type: float
    description: Fatty Liver Index score (0-100)
  - name: risk_category
    type: string
    description: Risk category - Low (<30), Indeterminate (30-59), or High (>=60)
---

# Fatty Liver Index

## Description
The Fatty Liver Index (FLI) is a non-invasive algorithm that estimates the probability of hepatic steatosis (fatty liver disease) based on anthropometric and laboratory parameters. It was developed and validated by Bedogni et al. (2006) in the Dionysos Nutrition & Liver Study.

## Clinical Use Case
The FLI is used to screen for non-alcoholic fatty liver disease (NAFLD) in patients with risk factors such as obesity, metabolic syndrome, or abnormal liver enzymes. It is particularly useful when imaging is not readily available or as a pre-test probability tool before further hepatic evaluation.

## Calculation Steps
1. Calculate the intermediate value y:
   y = 0.953 × ln(TG) + 0.139 × BMI + 0.718 × ln(WC) + 0.053 × GGT - 15.745
   Where:
   - TG = triglycerides in mg/dL
   - BMI = body mass index in kg/m²
   - WC = waist circumference in cm
   - GGT = gamma-glutamyl transferase in U/L

2. Calculate FLI:
   FLI = (e^y / (1 + e^y)) × 100

## Interpretation
- **FLI < 30**: Low probability of hepatic steatosis (rules out fatty liver with good negative predictive value)
- **FLI 30–59**: Indeterminate (intermediate probability; further evaluation may be needed)
- **FLI ≥ 60**: High probability of hepatic steatosis (rules in fatty liver with good positive predictive value)

## References
- Bedogni G, Bellentani S, Miglioli L, et al. The Fatty Liver Index: a simple and accurate predictor of hepatic steatosis in the general population. BMC Gastroenterol. 2006;6:33.
- The FLI has been validated in multiple populations and shows AUC ~0.84 for detecting hepatic steatosis.

## How to Run

python Fatty Liver Index/scripts/main.py --patient_id <PATIENT_ID>

Optional: If waist circumference is not available in the database, provide it as an override:
python Fatty Liver Index/scripts/main.py --patient_id <PATIENT_ID> --waist_cm <WAIST_IN_CM>
