---
name: Wells' Criteria for Pulmonary Embolism
description: Calculates the Wells' score to determine clinical probability of pulmonary embolism
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: wells_score
    type: float
    description: Total Wells' score
  - name: pe_probability
    type: string
    description: Clinical probability category (PE Unlikely or PE Likely)
  - name: criteria_details
    type: string
    description: Breakdown of each criterion and its score
---

# Wells' Criteria for Pulmonary Embolism

## Description
The Wells' Criteria for Pulmonary Embolism is a clinical prediction rule used to estimate the pretest probability of pulmonary embolism (PE) in patients presenting with symptoms suggestive of PE. It helps guide the diagnostic workup approach.

## Clinical Use Case
Used in the emergency department or inpatient setting when a patient presents with symptoms suggestive of PE (e.g., chest pain, dyspnea, tachycardia) to determine the likelihood of PE and guide further diagnostic testing (D-dimer vs. CT pulmonary angiography).

## Calculation Steps
The Wells' score is calculated by summing the following criteria:

| Criterion | Points |
|---|---|
| Previously diagnosed DVT or PE | 1.5 |
| Heart rate ≥ 100 bpm | 1.5 |
| Surgery or immobilization within the past 30 days | 1.5 |
| Hemoptysis | 1.0 |
| Active malignancy (treatment within 6 months or palliative) | 1.0 |
| Clinical signs/symptoms of DVT (leg swelling, pain with palpation) | 3.0 |
| PE is most likely diagnosis (or equally likely) | 3.0 |

**Total Score Interpretation:**
- Score ≤ 4: PE Unlikely (consider D-dimer)
- Score > 4: PE Likely (proceed directly to imaging, e.g., CTPA)

## Data Sources from EHR
- **vital_signs**: Heart rate (tachycardia check)
- **admission_record**: Chief complaints, present illness, past medical history, physical examination (for DVT signs, hemoptysis, surgery/immobilization, clinical assessment of PE likelihood)
- **diagnostic_record**: Previous DVT/PE diagnoses, malignancy diagnoses
- **anethesia_record**: Recent surgery
- **patient_information**: Basic demographics

## Interpretation
- **PE Unlikely (Score ≤ 4)**: Consider D-dimer testing; if D-dimer negative, PE can be reasonably excluded without imaging.
- **PE Likely (Score > 4)**: Proceed directly to CT pulmonary angiography (CTPA) or ventilation-perfusion (V/Q) scan; D-dimer alone is insufficient to rule out PE.

## References
- Wells PS, et al. Derivation of a simple clinical model to categorize patients probability of pulmonary embolism: increasing the models utility with the SimpliRED D-dimer. Thromb Haemost. 2000;83(3):416-420.
- Wolf SJ, et al. Prospective validation of Wells Criteria in the evaluation of patients with suspected pulmonary embolism. Ann Emerg Med. 2004;44(5):503-510.

## How to Run
bash
python "Wells' Criteria for Pulmonary Embolism/scripts/main.py" --patient_id <PATIENT_ID>
