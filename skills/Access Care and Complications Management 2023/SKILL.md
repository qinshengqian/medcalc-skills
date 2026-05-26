---
name: Access Care and Complications Management 2023
description: Comprehensive paracentesis access care and complications management calculator for patients undergoing therapeutic paracentesis, incorporating SAAG-based etiology classification, large-volume paracentesis albumin replacement, bleeding risk stratification, hemodynamic monitoring, and post-procedure site care planning.
inputs:
  - name: patient_id
    type: string
    description: Unique patient identifier in the EHR database
outputs:
  - name: saag
    type: float
    description: Serum-Ascites Albumin Gradient in g/dL
  - name: ascites_etiology
    type: string
    description: Classification of ascites etiology (portal hypertensive vs non-portal hypertensive)
  - name: is_large_volume_paracentesis
    type: boolean
    description: Whether the paracentesis qualifies as large-volume (>=5 L removed)
  - name: volume_removed_liters
    type: float
    description: Volume of ascitic fluid removed in liters
  - name: albumin_recommended_grams
    type: float
    description: Recommended albumin replacement dose in grams
  - name: albumin_administered_grams
    type: float
    description: Albumin actually administered in grams
  - name: albumin_replacement_adequate
    type: boolean
    description: Whether administered albumin meets or exceeds recommended dose
  - name: bleeding_risk_level
    type: string
    description: Bleeding risk stratification (High/Moderate/Low) based on INR and platelet count
  - name: hemodynamic_instability_risk
    type: string
    description: Risk level for post-paracentesis circulatory dysfunction (High/Moderate/Low)
  - name: monitoring_intensity
    type: string
    description: Recommended post-procedure monitoring intensity (Enhanced/Standard/Basic)
  - name: access_site_care
    type: string
    description: Recommended access site care protocol
  - name: escalation_parameters
    type: string
    description: Clinical parameters that should prompt escalation of care
  - name: repeat_procedure_recommendation
    type: string
    description: Guidance on need for repeat paracentesis
---

# Access Care and Complications Management 2023

## Description
This calculator provides a comprehensive assessment for patients undergoing therapeutic paracentesis, integrating multiple clinical domains to guide post-procedure care and complication prevention. It is based on current clinical guidelines including AASLD practice guidance for ascites management and the 2023 EASL clinical practice guidelines on decompensated cirrhosis.

## Clinical Use Case
Use this calculator for any patient with cirrhosis or chronic liver disease undergoing therapeutic paracentesis, especially those with:
- Large-volume paracentesis (>=5 L fluid removal)
- Coagulopathy (elevated INR) or thrombocytopenia
- Baseline hemodynamic compromise (low blood pressure, elevated creatinine)
- Hyponatremia suggesting advanced liver disease
- Anticipated need for repeat procedures

## Calculation Steps

### 1. SAAG Calculation and Etiology Classification
- SAAG = Serum Albumin (g/dL) - Ascitic Fluid Albumin (g/dL)
- SAAG >= 1.1 g/dL: Portal hypertensive ascites
- SAAG < 1.1 g/dL: Non-portal hypertensive ascites

### 2. Large-Volume Paracentesis (LVP) Identification
- LVP defined as removal of >= 5 liters of ascitic fluid
- LVP requires albumin replacement to prevent post-paracentesis circulatory dysfunction (PPCD)

### 3. Albumin Replacement Dosing
- For LVP (>=5 L): Administer 8 g of 25% albumin per liter of fluid removed
- For non-LVP (<5 L): Albumin replacement generally not required unless high-risk patient

### 4. Bleeding Risk Stratification
- **High risk**: INR > 2.0 OR Platelets < 50 x10^3/uL
- **Moderate risk**: INR 1.5-2.0 AND/OR Platelets 50-100 x10^3/uL
- **Low risk**: INR < 1.5 AND Platelets > 100 x10^3/uL
- Note: Routine correction of coagulopathy before paracentesis is NOT recommended per AASLD guidelines

### 5. Hemodynamic Instability Risk
- **High risk**: Baseline SBP < 100 mmHg OR Creatinine > 1.5 mg/dL OR Hyponatremia (Na < 130 mEq/L) AND LVP
- **Moderate risk**: Baseline SBP 100-110 mmHg OR Creatinine 1.3-1.5 mg/dL OR Hyponatremia (Na 130-135) AND LVP
- **Low risk**: Baseline SBP > 110 mmHg AND Creatinine < 1.3 mg/dL AND Na >= 135

### 6. Monitoring Intensity
- **Enhanced**: Vitals every 30 min x 4 hours; strict I&O; orthostatic BP checks; renal function panel at 6-12 hours
- **Standard**: Vitals every 60 min x 4 hours; I&O monitoring; repeat labs if symptomatic
- **Basic**: Vitals per routine; site check at 4 hours

### 7. Access Site Care
- Maintain occlusive dressing x 24-48 hours
- Monitor for leakage, hematoma, or signs of infection
- For persistent leakage: apply pressure dressing; consider suture closure if needed

### 8. Escalation Parameters
- SBP drop > 20 mmHg or SBP < 90 mmHg
- Heart rate increase > 20 bpm or HR > 110 bpm
- Acute kidney injury (creatinine rise > 0.3 mg/dL from baseline)
- Active bleeding from access site
- Signs of peritonitis (fever, abdominal pain, tenderness)
- Worsening hyponatremia

## Interpretation
- A SAAG >= 1.1 g/dL confirms portal hypertension as the etiology of ascites
- Large-volume paracentesis requires albumin replacement (8 g/L) to prevent PPCD
- Patients with baseline hemodynamic compromise and renal dysfunction require enhanced monitoring
- Coagulopathy and thrombocytopenia increase bleeding risk but do not routinely require correction before paracentesis
- Repeat paracentesis planning should account for cumulative risk with each procedure

## References
1. Runyon BA, AASLD Practice Guidance Committee. Management of adult patients with ascites due to cirrhosis: Update 2012. Hepatology. 2013;57(4):1651-1657.
2. EASL Clinical Practice Guidelines for the management of patients with decompensated cirrhosis. J Hepatol. 2018;69(2):406-460.
3. Bernardi M, Caraceni P, Navickis RJ, Wilkes MM. Albumin infusion in patients undergoing large-volume paracentesis: A meta-analysis of randomized trials. Hepatology. 2012;55(4):1172-1181.
4. Singh V, Dheerendra PC, Singh B, et al. Midodrine versus albumin in the prevention of paracentesis-induced circulatory dysfunction in patients with cirrhosis: A randomized pilot study. Am J Gastroenterol. 2008;103(6):1399-1405.

## How to Run
bash
python Access Care and Complications Management 2023/scripts/main.py --patient_id <PATIENT_ID>
