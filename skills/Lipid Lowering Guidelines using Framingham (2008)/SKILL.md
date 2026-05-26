---
name: Lipid Lowering Guidelines using Framingham (2008)
description: Calculates 10-year cardiovascular disease risk using the Framingham (2008) model and provides lipid-lowering therapy recommendations based on risk strata and LDL cholesterol levels.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: risk_10yr
    type: float
    description: 10-year Framingham CVD risk percentage
  - name: risk_category
    type: string
    description: Risk category (Low <10%, Moderate 10-19%, High >=20%)
  - name: ldl_value
    type: float
    description: LDL cholesterol value in mg/dL
  - name: statin_recommendation
    type: string
    description: Recommended intensity of statin therapy
  - name: ldl_goal
    type: string
    description: Target LDL cholesterol goal based on risk stratum
---

# Lipid Lowering Guidelines using Framingham (2008)

## Description
This calculator estimates 10-year cardiovascular disease risk using the Framingham Heart Study 2008 general cardiovascular risk profile (D'Agostino et al., Circulation 2008) and applies evidence-based lipid-lowering guidelines to determine appropriate statin therapy intensity and LDL cholesterol targets.

## Clinical Use Case
Use this calculator for primary prevention patients without known atherosclerotic cardiovascular disease who require cardiovascular risk assessment and lipid-lowering therapy guidance. It is particularly useful when determining whether to initiate statin therapy and at what intensity based on a patient's absolute risk and LDL cholesterol level.

## Calculation Steps

### Step 1: Calculate Framingham 10-Year CVD Risk
The Framingham (2008) model uses the following inputs:
- Age
- Sex
- Total cholesterol (mg/dL)
- HDL cholesterol (mg/dL)
- Systolic blood pressure (mmHg)
- Treatment for hypertension (yes/no)
- Current smoker (yes/no)
- Diabetes (yes/no)

The model applies sex-specific weighted coefficients to each risk factor, sums them into a linear predictor, and converts to a 10-year probability using a baseline survival function.

### Step 2: Determine Risk Category
- **High Risk**: 10-year risk >= 20%
- **Moderate Risk**: 10-year risk 10-19%
- **Low Risk**: 10-year risk < 10%

### Step 3: Apply Lipid-Lowering Guidelines
Based on risk category and LDL cholesterol level:

| Risk Category | LDL Goal | Statin Recommendation |
|---------------|----------|---------------------|
| High (>=20%) | <70 mg/dL | High-intensity statin indicated |
| Moderate (10-19%) | <100 mg/dL | Moderate to high-intensity statin considered |
| Low (<10%) | <130 mg/dL | Lifestyle modification first; statin if LDL >= 160 mg/dL |

### Step 4: Risk Enhancers
Consider additional factors that may favor statin initiation:
- Family history of premature ASCVD
- Metabolic syndrome
- Chronic kidney disease
- Chronic inflammatory conditions
- Elevated lipoprotein(a)
- Elevated high-sensitivity CRP

## Interpretation
- The Framingham (2008) risk score provides a validated estimate of 10-year CVD risk
- Treatment decisions should integrate the risk estimate with LDL level and patient preferences
- For borderline-risk patients, risk enhancers or coronary calcium scoring may guide shared decision-making

## References
1. D'Agostino RB Sr, Vasan RS, Pencina MJ, et al. General cardiovascular risk profile for use in primary care: the Framingham Heart Study. Circulation. 2008;117(6):743-753.
2. McPherson R et al. Canadian Cardiovascular Society position statement—recommendations for the diagnosis and treatment of dyslipidemia and prevention of cardiovascular disease. Can J Cardiol. 2006;22(11):913-927.
3. Grundy SM et al. 2018 AHA/ACC/AACVPR/AAPA/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Blood Cholesterol. Circulation. 2019;139(25):e1082-e1143.

## How to Run
bash
python "Lipid Lowering Guidelines using Framingham (2008)/scripts/main.py" --patient_id <PATIENT_ID>
