---
name: HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors
description: Stratifies cardiotoxicity risk in cancer patients scheduled to receive VEGF inhibitor therapy based on cardiovascular history, biomarkers, demographics, and risk factors.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: risk_category
    type: string
    description: Overall cardiotoxicity risk category (Low, Moderate, High, Very High)
  - name: medium_risk_points
    type: integer
    description: Total medium risk factor points accumulated
  - name: very_high_risk_present
    type: boolean
    description: Whether any very high risk factor is present
  - name: high_risk_present
    type: boolean
    description: Whether any high risk factor is present
  - name: risk_factor_details
    type: string
    description: Detailed breakdown of identified risk factors and their classifications
---

# HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors

## Description
The HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors stratifies cancer patients before starting VEGF inhibitor therapy into four cardiotoxicity risk categories: Low, Moderate, High, and Very High. This tool was developed by the Heart Failure Association of the European Society of Cardiology (HFA) in collaboration with the International Cardio-Oncology Society (ICOS) and is endorsed by the 2022 ESC Guidelines on Cardio-Oncology.

## Clinical Use Case
This tool should be used prior to initiating VEGF inhibitor therapy (e.g., bevacizumab, sunitinib, pazopanib, axitinib, cabozantinib, lenvatinib, sorafenib, regorafenib, vandetanib, aflibercept, ramucirumab) to assess baseline cardiovascular risk and guide surveillance and management strategies.

## Calculation Steps

### Step 1: Identify Very High Risk Factors (any present → Very High overall risk)
- Heart failure or cardiomyopathy
- Arterial vascular disease (IHD, PCI, CABG, stable angina, TIA, stroke, PVD)

### Step 2: Identify High Risk Factors (any present → High overall risk)
- Venous thrombosis (DVT or PE)
- Baseline LVEF <50%
- QTc ≥480 ms
- Age ≥75 years
- Hypertension
- Prior anthracycline exposure

### Step 3: Identify Medium Risk Factors
**Medium Risk (2 points each):**
- Borderline LVEF 50-54%
- QTc 450–479 ms (men) or 460–479 ms (women)
- Arrhythmia (AF, atrial flutter, VT, VF)

**Medium Risk (1 point each):**
- Elevated baseline troponin
- Elevated baseline BNP or NT-proBNP
- Age 65-74 years
- Diabetes mellitus
- Chronic kidney disease (eGFR <60 mL/min/1.73m²)
- Proteinuria
- Hyperlipidemia
- Prior radiotherapy to left chest or mediastinum
- Current smoker or significant smoking history
- Obesity (BMI >30 kg/m²)

### Step 4: Determine Overall Risk Category
- **Very High risk:** One or more very high risk factor present
- **High risk:** One or more high risk factor present, OR medium risk factor points totaling ≥5
- **Moderate risk:** Medium risk factor points totaling 2-4
- **Low risk:** No risk factors or one medium₁ (1-point) risk factor only

## Interpretation
- **Low risk:** Continue treatment with appropriate cardiovascular surveillance.
- **Moderate risk:** Requires closer monitoring of cardiovascular health. Consider cardio-oncology or cardiology referral.
- **High and Very High risk:** Discuss risks and benefits of proposed chemotherapy. Initiate closer cardiac monitoring. Refer for cardio-oncology or cardiology assessment to optimize risk factors and provide a personalized management plan.

## References
1. Lyon AR, Dent S, Stanway S, et al. Baseline cardiovascular risk assessment in cancer patients scheduled to receive cardiotoxic cancer therapies: a position statement and new risk assessment tools from the Cardio-Oncology Study Group of the Heart Failure Association of the European Society of Cardiology in collaboration with the International Cardio-Oncology Society. Eur J Heart Fail. 2020;22(11):1945-1960.
2. Lyon AR, López-Fernández T, Couch LS, et al. 2022 ESC Guidelines on cardio-oncology developed in collaboration with the European Hematology Association (EHA), the European Society for Therapeutic Radiology and Oncology (ESTRO) and the International Cardio-Oncology Society (IC-OS). Eur Heart J. 2022;43(41):4229-4361.

## How to Run
bash
python "HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors/scripts/main.py" --patient_id <PATIENT_ID>
