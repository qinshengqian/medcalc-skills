---
name: RESP (Respiratory ECMO Survival Prediction) Score
description: Predicts in-hospital survival in adult patients after ECMO for acute respiratory failure.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: immunocompromised
    type: boolean
    description: Any malignancy, solid organ transplant, HIV, or cirrhosis at time of ECMO
  - name: ventilation_duration_days
    type: float
    description: Duration of mechanical ventilation before ECMO initiation (in days)
  - name: respiratory_diagnosis
    type: string
    description: Primary respiratory diagnosis category (Viral pneumonia, Bacterial pneumonia, Asthma, Trauma or burn, Aspiration pneumonitis, Other acute respiratory diagnosis, Nonrespiratory or chronic respiratory diagnosis)
  - name: cns_dysfunction
    type: boolean
    description: History of CNS dysfunction (neurotrauma, stroke, encephalopathy, cerebral embolism, or seizure/epilepsy)
  - name: nonpulmonary_infection
    type: boolean
    description: Acute associated nonpulmonary infection (any other bacterial, viral, parasitic, or fungal infection not involving the lung)
  - name: neuromuscular_blockade
    type: boolean
    description: Use of neuromuscular blockade before ECMO
  - name: nitric_oxide
    type: boolean
    description: Use of inhaled nitric oxide before ECMO
  - name: bicarbonate_infusion
    type: boolean
    description: Use of bicarbonate infusion before ECMO
  - name: cardiac_arrest
    type: boolean
    description: Occurrence of cardiac arrest before ECMO
  - name: paco2
    type: float
    description: PaCO2 in mmHg
  - name: peak_inspiratory_pressure
    type: float
    description: Peak inspiratory pressure in cm H2O
outputs:
  - name: resp_score
    type: integer
    description: Total RESP score ranging from -22 to 15
  - name: survival_class
    type: string
    description: Predicted survival class (I-V) based on score
  - name: predicted_survival
    type: string
    description: Estimated in-hospital survival percentage
---

# RESP (Respiratory ECMO Survival Prediction) Score

## Description
The Respiratory Extracorporeal Membrane Oxygenation Survival Prediction (RESP) Score predicts in-hospital survival after ECMO for acute respiratory failure. It was developed and validated using a large international cohort and provides a standardized tool for estimating survival probability in patients being considered for venovenous ECMO.

## Clinical Use Case
The RESP Score is used when evaluating adult patients with severe acute respiratory failure who are being considered for ECMO support. It helps clinicians estimate the likelihood of in-hospital survival and can inform shared decision-making about whether to initiate ECMO. It is particularly relevant for patients with ARDS, pneumonia, and other causes of acute respiratory failure.

## Calculation Steps

### Point Assignments:

| Parameter | Criteria | Points |
|-----------|----------|--------|
| **Age, years** | 18–49 | 0 |
| | 50–59 | -2 |
| | ≥60 | -3 |
| **Immunocompromised** | No | 0 |
| | Yes (malignancy, transplant, HIV, cirrhosis) | -2 |
| **MV duration before ECMO** | >7 days | 0 |
| | 48 hours to 7 days | +1 |
| | <48 hours | +3 |
| **Respiratory diagnosis** | Viral pneumonia | +3 |
| | Bacterial pneumonia | +3 |
| | Asthma | +11 |
| | Trauma or burn | +3 |
| | Aspiration pneumonitis | +5 |
| | Other acute respiratory diagnosis | +1 |
| | Nonrespiratory/chronic respiratory | 0 |
| **CNS dysfunction** | No | 0 |
| | Yes | -7 |
| **Acute nonpulmonary infection** | No | 0 |
| | Yes | -3 |
| **Neuromuscular blockade** | No | 0 |
| | Yes | +1 |
| **Nitric oxide** | No | 0 |
| | Yes | -1 |
| **Bicarbonate infusion** | No | 0 |
| | Yes | -2 |
| **Cardiac arrest** | No | 0 |
| | Yes | -2 |
| **PaCO2 ≥75 mmHg** | No | 0 |
| | Yes | -1 |
| **PIP ≥42 cm H2O** | No | 0 |
| | Yes | -1 |

### Survival Class Interpretation:

| Class | Score Range | Estimated Survival |
|-------|-------------|-------------------|
| I | ≥6 | ~75–92% |
| II | 3 to 5 | ~57–67% |
| III | -1 to 2 | ~42–48% |
| IV | -5 to -2 | ~25–30% |
| V | ≤-6 | ~8–18% |

## Data Detection Notes
- **CNS dysfunction**: The RESP score defines CNS dysfunction as a HISTORY of structural neurological conditions (neurotrauma, stroke, encephalopathy, cerebral embolism, seizure/epilepsy). This does NOT include acute altered mental status from sedation, septic encephalopathy, or metabolic encephalopathy secondary to the current critical illness.
  - Diagnostic records are checked for structural CNS diagnoses.
  - Only `past_medical_history` (admission record) and `medical_history` (exam reports) are checked for historical CNS conditions—not acute findings in physical exam or chief complaints.
  - GCS values in clinical text are only counted if <8 AND not in a sedation context (e.g., 'sedated', 'off sedation'). GCS 8-14 in a sedated ICU patient does not qualify.
- **MV duration**: Calculated from admission timestamp to latest clinical event if timestamps available. Falls back to text-based estimation from clinical narrative. If neither is available, defaults to 0 points. Clinicians should manually verify and correct if the patient was intubated <48 hours before ECMO consideration (+3 points).
- **Admission record** past_medical_history is the primary field checked for historical CNS conditions; physical_examination and chief_complaints are NOT used for CNS dysfunction detection since they reflect acute findings.

## Interpretation
- **Higher scores** indicate a greater likelihood of in-hospital survival with ECMO.
- **Lower scores** indicate higher mortality risk and may prompt consideration of futility or alternative strategies.
- The score should be used as one component of comprehensive clinical decision-making, not as the sole criterion for ECMO initiation.
- Comprehensive decision-making should not be based solely on one prediction rule, and the threshold to initiate ECMO may vary by institution.

## How to Run
bash
python "RESP (Respiratory ECMO Survival Prediction) Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Schmidt M, Bailey M, Sheldrake J, et al. Predicting survival after extracorporeal membrane oxygenation for severe acute respiratory failure. The Respiratory ECMO Survival Prediction (RESP) Score. *Am J Respir Crit Care Med*. 2014;189(11):1374-1382.
- MDCalc: https://www.mdcalc.com/calc/10143/resp-respiratory-ecmo-survival-prediction-score