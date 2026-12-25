---
name: Metabolic Syndrome (IDF)
description: Assesses metabolic syndrome using the International Diabetes Federation (IDF) 2006 consensus criteria, requiring central obesity plus at least two additional cardiometabolic risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: metabolic_syndrome
    type: string
    description: Whether the patient meets IDF criteria for metabolic syndrome (Yes/No)
  - name: central_obesity
    type: boolean
    description: Whether central obesity criterion is met (waist circumference above ethnicity-specific threshold)
  - name: elevated_triglycerides
    type: boolean
    description: Whether triglycerides >= 150 mg/dL or on lipid-lowering treatment
  - name: reduced_hdl
    type: boolean
    description: Whether HDL < 40 mg/dL (males) or < 50 mg/dL (females) or on lipid-lowering treatment
  - name: elevated_blood_pressure
    type: boolean
    description: Whether SBP >= 130 or DBP >= 85 mmHg or on antihypertensive treatment
  - name: elevated_fasting_glucose
    type: boolean
    description: Whether fasting glucose >= 100 mg/dL or on glucose-lowering treatment or previously diagnosed T2DM
  - name: criteria_met_count
    type: integer
    description: Number of the four additional criteria met (requires >= 2)
---

# Metabolic Syndrome (IDF)

## Description
The IDF Metabolic Syndrome calculator evaluates whether a patient meets the International Diabetes Federation's 2006 consensus definition of metabolic syndrome. This definition requires central obesity (waist circumference above ethnicity-specific thresholds) as a mandatory criterion, plus at least two of four additional cardiometabolic risk factors.

## Clinical Use Case
Used to formally identify patients with metabolic syndrome, which carries significantly increased risk for cardiovascular disease, type 2 diabetes, and non-alcoholic fatty liver disease. Identification prompts more aggressive risk factor management.

## Calculation Steps

### Step 1: Assess Central Obesity (MANDATORY)
Measure waist circumference and compare to ethnicity-specific IDF thresholds:
- Europid/White males: ≥ 94 cm
- Europid/White females: ≥ 80 cm
- South Asian/Chinese/Japanese males: ≥ 90 cm
- South Asian/Chinese/Japanese females: ≥ 80 cm
- Ethnicity unknown or other: Use Europid thresholds

### Step 2: Assess Additional Criteria (need ≥ 2 of 4)
1. **Elevated Triglycerides**: ≥ 150 mg/dL (1.7 mmol/L) or on specific treatment for this lipid abnormality
2. **Reduced HDL Cholesterol**: < 40 mg/dL (1.03 mmol/L) in males; < 50 mg/dL (1.29 mmol/L) in females, or on specific treatment for this lipid abnormality
3. **Elevated Blood Pressure**: Systolic BP ≥ 130 mmHg or Diastolic BP ≥ 85 mmHg, or on antihypertensive treatment
4. **Elevated Fasting Glucose**: ≥ 100 mg/dL (5.6 mmol/L), or on glucose-lowering treatment, or previously diagnosed type 2 diabetes

### Step 3: Determine Metabolic Syndrome
- Central obesity MUST be present
- Plus at least 2 of the 4 additional criteria
- If both conditions met → Metabolic Syndrome present

## Interpretation
- **Metabolic Syndrome Present**: Significantly elevated cardiovascular and diabetes risk; aggressive multimodal risk factor management indicated
- **Not Present**: Continue routine risk assessment; reassess if risk factors develop

## IDF Waist Circumference Thresholds by Ethnicity
| Ethnicity | Male Threshold | Female Threshold |
|-----------|---------------|------------------|
| Europid/White | ≥ 94 cm | ≥ 80 cm |
| South Asian | ≥ 90 cm | ≥ 80 cm |
| Chinese | ≥ 90 cm | ≥ 80 cm |
| Japanese | ≥ 90 cm | ≥ 80 cm |
| Ethnicity unknown/Other | ≥ 94 cm | ≥ 80 cm |

## References
- Alberti KG, Zimmet P, Shaw J; IDF Epidemiology Task Force Consensus Group. The metabolic syndrome—a new worldwide definition. Lancet. 2005;366(9491):1059-1062.
- Alberti KG, Eckel RH, Grundy SM, et al. Harmonizing the metabolic syndrome: a joint interim statement. Circulation. 2009;120(16):1640-1645.

## How to Run

python Metabolic Syndrome (IDF)/scripts/main.py --patient_id <PATIENT_ID>
