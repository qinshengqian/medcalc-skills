---
name: Canadian Transient Ischemic Attack (TIA) Score
description: Identifies risk of stroke in the next 7 days in patients who experienced symptoms of TIA.
inputs:
  - name: first_tia
    type: boolean
    description: Whether this is the first TIA in the patient's lifetime
  - name: symptom_duration_minutes
    type: integer
    description: Duration of TIA symptoms in minutes
  - name: carotid_stenosis
    type: boolean
    description: History of carotid stenosis
  - name: antiplatelet_therapy
    type: boolean
    description: Whether the patient is already on antiplatelet therapy
  - name: gait_disturbance
    type: boolean
    description: History of gait disturbance during the TIA
  - name: unilateral_weakness
    type: boolean
    description: History of unilateral weakness during the TIA
  - name: vertigo
    type: boolean
    description: History of vertigo during the TIA
  - name: dysarthria_aphasia
    type: boolean
    description: Dysarthria or aphasia (history or examination)
  - name: diastolic_bp
    type: integer
    description: Initial triage diastolic blood pressure in mmHg
  - name: atrial_fibrillation_ecg
    type: boolean
    description: Atrial fibrillation on ECG
  - name: ct_infarction
    type: boolean
    description: Infarction (new or old) on CT head
  - name: platelet_count
    type: float
    description: Platelet count in x10^9/L
  - name: glucose_mmol_L
    type: float
    description: Blood glucose in mmol/L
outputs:
  - name: canadian_tia_score
    type: integer
    description: Total Canadian TIA Score
  - name: risk_category
    type: string
    description: Risk category (Low/Intermediate/High)
  - name: seven_day_stroke_risk
    type: string
    description: Estimated 7-day stroke risk based on score
---

# Canadian Transient Ischemic Attack (TIA) Score

## Description
The Canadian TIA Score is a validated clinical decision tool that identifies the risk of stroke in the next 7 days in patients who experienced symptoms of transient ischemic attack (TIA). It was found to be more accurate than the ABCD² and ABCD²I scores in determining risk for stroke within 7 days of a TIA.

## Clinical Use Case
This score is used in the emergency department for patients presenting with TIA symptoms that have resolved. It helps clinicians decide between:
- **Low risk (scores ≤3):** Outpatient management with a primary care physician
- **Intermediate risk (scores 4–8):** Investigations with follow-up within 2 days, including a full workup for the cause of TIA
- **High risk (scores ≥9):** Same-visit consultation and investigations

This calculator is often used after initial ABCD² scoring to further refine risk stratification, particularly for patients with intermediate ABCD² scores.

## Calculation Steps
The score is calculated by summing the following components:

### Clinical Findings
| Factor | Points |
|--------|--------|
| First TIA in lifetime | +2 |
| Symptoms ≥10 mins | +2 |
| History of carotid stenosis | +2 |
| Already on antiplatelet therapy | +3 |
| History of gait disturbance | +1 |
| History of unilateral weakness | +1 |
| History of vertigo | -3 |
| Initial triage diastolic BP ≥110 mmHg | +3 |
| Dysarthria or aphasia (history or exam) | +1 |

### Investigations in Emergency Department
| Factor | Points |
|--------|--------|
| Atrial fibrillation on ECG | +2 |
| Infarction (new or old) on CT | +1 |
| Platelet count ≥400×10⁹/L | +2 |
| Glucose ≥15 mmol/L (270 mg/dL) | +3 |

### Risk Stratification
| Score Range | Risk Category | Recommended Management |
|-------------|---------------|----------------------|
| ≤3 | Low | Outpatient management with primary care physician |
| 4-8 | Intermediate | Investigations with follow-up within 2 days |
| ≥9 | High | Same-visit consultation and investigations |

## Interpretation
- A higher score indicates greater risk of stroke within 7 days
- The score should only be used in conjunction with clinical judgment and specialist recommendations
- Patients scoring ≥9 are at high risk and require same-visit specialist consultation and urgent workup

## How to Run
bash
python "Canadian Transient Ischemic Attack (TIA) Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Perry JJ, et al. Prospective validation of Canadian TIA Score and comparison with ABCD2 and ABCD2i for subsequent stroke risk after transient ischaemic attack. Lancet Neurol. 2021;20(4):285-294.
- Perry JJ, et al. A prospective cohort study of patients with transient ischemic attack to identify high-risk clinical features. Stroke. 2014;45(1):168-174.