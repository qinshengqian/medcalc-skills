---
name: Winters' Formula for Metabolic Acidosis Compensation
description: Calculates the expected pCO2 for appropriate respiratory compensation in metabolic acidosis using Winters' Formula, and compares it to the patient's actual pCO2 to determine if compensation is adequate, inadequate, or excessive.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for HCO3 and pCO2 values.
outputs:
  - name: expected_pCO2
    type: float
    description: The midpoint expected pCO2 calculated as 1.5 * HCO3 + 8
  - name: expected_pCO2_low
    type: float
    description: Lower bound of expected pCO2 range (expected_pCO2 - 2)
  - name: expected_pCO2_high
    type: float
    description: Upper bound of expected pCO2 range (expected_pCO2 + 2)
  - name: actual_pCO2
    type: float
    description: The patient's measured pCO2 from blood gas
  - name: HCO3
    type: float
    description: The patient's measured bicarbonate from blood gas or metabolic panel
  - name: compensation_status
    type: string
    description: Whether respiratory compensation is appropriate, inadequate, excessive, or unknown (if pCO2 unavailable)
---

# Winters' Formula for Metabolic Acidosis Compensation

## Description
Winters' Formula is used to predict the expected arterial pCO2 in patients with metabolic acidosis. It helps clinicians determine whether the patient's respiratory compensation is appropriate for the degree of metabolic acidosis, or whether there is an additional primary respiratory disorder (concurrent respiratory acidosis or alkalosis).

## Clinical Use Case
This calculator is essential when evaluating a patient with metabolic acidosis to:
- Confirm appropriate respiratory compensation
- Detect mixed acid-base disorders (e.g., metabolic acidosis with concurrent respiratory acidosis or alkalosis)
- Guide decisions about ventilatory support

## Calculation Steps
1. Obtain the patient's HCO3 (bicarbonate) from blood gas or metabolic panel
2. Calculate expected pCO2 = 1.5 × HCO3 + 8 ± 2
3. Compare the patient's actual pCO2 to the expected range
4. Interpret:
   - If actual pCO2 falls within the expected range (18-22 for typical values), respiratory compensation is **appropriate**
   - If actual pCO2 is **higher** than the expected range, there is **inadequate compensation** (concurrent respiratory acidosis)
   - If actual pCO2 is **lower** than the expected range, there is **excessive compensation** (concurrent respiratory alkalosis)

## Interpretation
- **Appropriate compensation**: The respiratory system is compensating as expected for the metabolic acidosis. No additional respiratory disorder.
- **Inadequate compensation (actual pCO2 > expected range)**: The patient is not breathing enough to compensate → concurrent respiratory acidosis → may need ventilatory support.
- **Excessive compensation (actual pCO2 < expected range)**: The patient is breathing more than needed → concurrent respiratory alkalosis → consider other causes of hyperventilation.

## References
- Winters RW. Terminology of acid-base disorders. Ann Intern Med. 1965;63:873-884.
- Narins RG, Emmett M. Simple and mixed acid-base disorders: a practical approach. Medicine (Baltimore). 1980;59(3):161-187.

## How to Run
bash
python "Winters' Formula for Metabolic Acidosis Compensation/scripts/main.py" --patient_id <PATIENT_ID>
