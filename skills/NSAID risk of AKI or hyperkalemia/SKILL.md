---
name: NSAID risk of AKI or hyperkalemia
description: Assesses the risk of acute kidney injury (AKI) and hyperkalemia when initiating NSAID therapy in patients with chronic kidney disease, particularly those on RAAS inhibitors and/or diuretics.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: risk_level
    type: string
    description: Overall risk level (Low, Moderate, High, Very High)
  - name: aki_risk_score
    type: integer
    description: Numerical AKI risk score (0-10)
  - name: hyperkalemia_risk_score
    type: integer
    description: Numerical hyperkalemia risk score (0-7)
  - name: triple_whammy
    type: boolean
    description: Whether the patient is at risk for the 'triple whammy' effect (NSAID + ACEi/ARB + diuretic)
  - name: recommendations
    type: string
    description: Clinical recommendations based on risk assessment
---

# NSAID Risk of AKI or Hyperkalemia

## Description
This calculator assesses the risk of acute kidney injury (AKI) and hyperkalemia when considering NSAID therapy in patients, particularly those with pre-existing chronic kidney disease (CKD) who are concurrently taking RAAS inhibitors (ACE inhibitors or ARBs) and/or diuretics.

## Clinical Use Case
Use this calculator when considering prescribing an NSAID to a patient with:
- Pre-existing CKD (any stage)
- Current use of ACE inhibitors or ARBs
- Current use of diuretics
- Advanced age (>65)
- High-normal or elevated potassium levels

The assessment is particularly critical for identifying the "triple whammy" scenario (NSAID + ACEi/ARB + diuretic), which dramatically increases AKI risk.

## Calculation Steps

### AKI Risk Score (0-10)
1. **CKD Stage** (0-3 points):
   - No CKD (eGFR ≥60): 0 points
   - Stage 3a (eGFR 45-59): 2 points
   - Stage 3b (eGFR 30-44): 3 points
   - Stage 4 (eGFR 15-29): 3 points
   - Stage 5 (eGFR <15): 3 points
2. **Concurrent RAAS Inhibitor** (0-2 points):
   - ACE inhibitor or ARB: 2 points
   - Neither: 0 points
3. **Concurrent Diuretic** (0-2 points):
   - Loop or thiazide diuretic: 2 points
   - Potassium-sparing diuretic: 2 points
   - No diuretic: 0 points
4. **Triple Whammy** (RAAS + Diuretic): +1 additional point if both RAAS inhibitor and diuretic present
5. **Age** (0-2 points):
   - ≥75 years: 2 points
   - 65-74 years: 1 point
   - <65 years: 0 points

### Hyperkalemia Risk Score (0-7)
1. **Current Potassium Level** (0-3 points):
   - K+ ≥5.5 mmol/L: 3 points
   - K+ 5.0-5.4 mmol/L: 2 points
   - K+ 4.5-4.9 mmol/L: 1 point
   - K+ <4.5 mmol/L: 0 points
2. **CKD Stage** (0-1 point):
   - eGFR <45: 1 point
   - eGFR ≥45: 0 points
3. **Concurrent RAAS Inhibitor**: 1 point
4. **Concurrent Potassium-Sparing Diuretic or Supplement**: 1 point
5. **Concurrent Non-Potassium-Sparing Diuretic**: -1 point (protective, lowers K+)

### Risk Level Classification
- **Low**: AKI risk ≤2, Hyperkalemia risk ≤1
- **Moderate**: AKI risk 3-4, Hyperkalemia risk 2-3
- **High**: AKI risk 5-7, Hyperkalemia risk 4-5
- **Very High**: AKI risk ≥8, Hyperkalemia risk ≥6, or Triple Whammy present with CKD

### Triple Whammy
The "triple whammy" occurs when NSAID is added to a patient already on both a RAAS inhibitor and a diuretic. This combination:
- ACEi/ARB: dilates efferent arteriole → reduces GFR
- Diuretic: reduces intravascular volume → reduces renal perfusion
- NSAID: constricts afferent arteriole → reduces GFR

The net effect is a dramatic reduction in glomerular filtration, predisposing to AKI.

## Interpretation
- **Low Risk**: NSAID may be used with standard monitoring
- **Moderate Risk**: NSAID may be used with caution; consider lowest effective dose, shortest duration; monitor renal function within 1-2 weeks
- **High Risk**: Avoid NSAIDs if possible; if essential, use lowest dose for shortest duration with close monitoring (renal function at 3-5 days, then weekly)
- **Very High Risk**: NSAIDs should be avoided; seek alternative analgesics

## Data Sources
- **order_inpatient**: Detects active inpatient medication orders (ACEi, ARB, diuretics, NSAIDs, potassium supplements)
- **admission_record**: Parses document_content and past_medical_history for home medication mentions
- **examination_report**: Parses medical_history and exam_findings for home medication mentions
- **laboratory_result**: Retrieves eGFR, creatinine, potassium, BUN, sodium, bicarbonate
- **diagnostic_record**: Identifies CKD diagnoses
- **vital_signs**: Retrieves weight and blood pressure

## References
1. Lapi F, et al. Concurrent use of diuretics, ACE inhibitors, or ARBs with NSAIDs and risk of AKI. BMJ. 2013;346:e8425.
2. Dreischulte T, et al. Combined use of NSAIDs with ACE inhibitors and diuretics (triple whammy): population-based cohort study. BMJ. 2020;368:m653.
3. KDIGO AKI Guideline 2012
4. ACR Guidelines for OA Management

## How to Run
bash
python "NSAID risk of AKI or hyperkalemia/scripts/main.py" --patient_id <PATIENT_ID>
