---
name: ACC/AHA Heart Failure Staging
description: Classifies patients into ACC/AHA heart failure stages (A through D) based on risk factors, structural heart disease, and symptoms
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: stage
    type: string
    description: ACC/AHA HF stage (A, B, C, or D)
  - name: stage_description
    type: string
    description: Full description of the assigned stage
  - name: risk_factors
    type: string
    description: Identified Stage A risk factors
  - name: structural_evidence
    type: string
    description: Evidence of structural heart disease or abnormal filling pressures (Stage B criteria)
  - name: symptom_evidence
    type: string
    description: Evidence of current or prior HF symptoms (Stage C/D criteria)
  - name: reasoning
    type: string
    description: Clinical reasoning for the stage assignment
---

# ACC/AHA Heart Failure Staging

## Description
The ACC/AHA Heart Failure Staging system classifies the progression of heart failure into four stages (A through D), focusing on the evolution and progression of the disease rather than symptom severity alone. This staging complements the NYHA functional classification.

## Clinical Use Case
Use this staging for patients being evaluated for heart failure to:
- Characterize disease progression and prognosis
- Guide preventive and therapeutic interventions
- Communicate disease severity among providers
- Determine appropriate treatment strategies

## Staging Criteria

### Stage A: At Risk for HF
Patients at risk for HF but without current or prior symptoms/signs of HF and without structural/functional heart disease or abnormal biomarkers.

**Risk factors include:**
- Hypertension
- Diabetes mellitus
- Obesity
- Metabolic syndrome
- Coronary artery disease
- Exposure to cardiotoxic agents
- Family history of cardiomyopathy
- Excessive alcohol use

### Stage B: Pre-Heart Failure
Patients without current or prior symptoms/signs of HF but with evidence of:
- Structural heart disease (e.g., LVH, enlarged LV, wall motion abnormalities, valvular disease)
- Increased filling pressures (elevated natriuretic peptide levels or elevated PCWP/LVEDP)
- Subclinical cardiac dysfunction on imaging

### Stage C: Symptomatic Heart Failure
Patients with current or prior symptoms/signs of HF AND underlying structural/functional cardiac abnormality.

**Key features:**
- Structural or functional heart disease is present
- Patient has or previously had symptoms of HF (dyspnea, fatigue, exercise intolerance, fluid retention)
- Signs of congestion (rales, edema, JVD, ascites)
- May be further classified by LVEF (HFrEF, HFmrEF, HFpEF)

### Stage D: Advanced Heart Failure
Patients with advanced HF requiring specialized interventions.

**Markers of Stage D:**
- Refractory symptoms despite optimal GDMT
- Recurrent hospitalizations or ED visits
- Need for inotropic support
- Consideration for advanced therapies (LVAD, transplant)
- Cardiac cachexia

## Calculation Steps
1. Query patient's admission record for past medical history (risk factors), present illness (symptoms), and physical examination (signs)
2. Query examination reports (echocardiogram, CXR) for structural/functional cardiac abnormalities
3. Query diagnostic records for comorbidities and prior HF diagnoses
4. Query laboratory results for elevated cardiac biomarkers (BNP, NT-proBNP)
5. Evaluate Stage A criteria: identify risk factors without structural disease or symptoms
6. Evaluate Stage B criteria: identify structural disease or elevated filling pressures without symptoms
7. Evaluate Stage C criteria: identify structural disease with current or prior symptoms
8. Evaluate Stage D criteria: identify advanced/refractory HF features
9. Assign the highest applicable stage (stages are progressive and do not regress)

## Interpretation
- **Stage A**: Focus on risk factor modification (lifestyle, BP control, DM management)
- **Stage B**: Initiate GDMT to prevent progression (ACEi/ARB/ARNI, beta-blocker, SGLT2i as appropriate)
- **Stage C**: Full GDMT plus symptom management (diuretics, device therapy as indicated)
- **Stage D**: Consider advanced therapies (LVAD, transplant, palliative care)

**Important**: Staging is progressive — once a patient reaches Stage C, they remain Stage C even if symptoms resolve with treatment. NYHA class may improve, but ACC/AHA stage does not regress.

## References
1. Yancy CW, et al. 2013 ACCF/AHA Guideline for the Management of Heart Failure. J Am Coll Cardiol. 2013;62(16):e147-e239.
2. Heidenreich PA, et al. 2022 AHA/ACC/HFSA Guideline for the Management of Heart Failure. J Am Coll Cardiol. 2022;79(17):e263-e421.
3. Hunt SA, et al. 2009 Focused Update Incorporated Into the ACC/AHA 2005 Guidelines for the Diagnosis and Management of Heart Failure in Adults. J Am Coll Cardiol. 2009;53(15):e1-e90.

## How to Run
bash
python "ACC-AHA Heart Failure Staging/scripts/main.py" --patient_id <PATIENT_ID>
