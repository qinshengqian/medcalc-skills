---
name: Trauma and Injury Severity Score (TRISS)
description: Estimates probability of survival for trauma patients using ISS, Revised Trauma Score (RTS), age, and mechanism of injury
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR
  - name: iss
    type: float
    description: Injury Severity Score from prior calculation
  - name: mechanism
    type: string
    description: Mechanism of injury - 'blunt' or 'penetrating'
  - name: age
    type: integer
    description: Patient age in years (optional, fallback if EHR age unavailable)
  - name: gcs
    type: integer
    description: Glasgow Coma Scale value override (optional, fallback if EHR GCS unavailable or incorrect)
outputs:
  - name: rts
    type: float
    description: Revised Trauma Score
  - name: triss_b
    type: float
    description: Logistic regression coefficient (b value)
  - name: ps
    type: float
    description: Estimated probability of survival (0 to 1)
---

# Trauma and Injury Severity Score (TRISS)

## Description
TRISS combines an anatomic severity measure (ISS) with a physiologic severity measure (Revised Trauma Score - RTS), patient age, and mechanism of injury to estimate the probability of survival for trauma patients. It is the most widely used trauma outcome prediction model.

## Clinical Use Case
- Triage and resource allocation in mass-casualty situations
- Benchmarking trauma center performance
- Guiding decisions about aggressiveness of surgical intervention vs. evacuation
- Prioritizing patients for limited OR time and blood products

## Calculation Steps

### Step 1: Calculate Revised Trauma Score (RTS)

RTS = 0.9368 × GCS_coded + 0.7326 × SBP_coded + 0.2908 × RR_coded

**GCS Coded Values:**
| GCS | Coded Value |
|-----|-------------|
| 13–15 | 4 |
| 9–12 | 3 |
| 6–8 | 2 |
| 4–5 | 1 |
| 3 | 0 |

**Systolic Blood Pressure Coded Values:**
| SBP (mmHg) | Coded Value |
|------------|-------------|
| ≥ 89 | 4 |
| 76–89 | 3 |
| 50–75 | 2 |
| 1–49 | 1 |
| 0 | 0 |

**Respiratory Rate Coded Values:**
| RR (breaths/min) | Coded Value |
|------------------|-------------|
| 10–29 | 4 |
| ≥ 30 | 3 |
| 6–9 | 2 |
| 1–5 | 1 |
| 0 | 0 |

### Step 2: Determine Age Coefficient
- Age < 55 years → age = 0
- Age ≥ 55 years → age = 1

### Step 3: Calculate TRISS logistic regression

**Blunt trauma coefficients:**
b = -0.4499 + 0.8085 × RTS + (-0.0835) × ISS + (-1.7430) × Age

**Penetrating trauma coefficients:**
b = -2.5355 + 0.9934 × RTS + (-0.0651) × ISS + (-1.1360) × Age

### Step 4: Calculate Probability of Survival

Ps = 1 / (1 + e^(-b))

## Interpretation

| Ps Range | Interpretation |
|----------|----------------|
| Ps > 0.50 | Survival expected; standard trauma care |
| Ps ≤ 0.50 | High risk of mortality; consider most aggressive interventions |
| Ps < 0.25 | Very high mortality risk; prioritize resources accordingly |

**Unexpected outcomes:**
- Ps > 0.50 with death → Unexpected death (potential quality improvement issue)
- Ps ≤ 0.50 with survival → Unexpected survival

## How to Run
bash
python "Trauma Score and Injury Severity Score (TRISS)/scripts/main.py" --patient_id <PATIENT_ID> --iss <ISS_VALUE> --mechanism <blunt|penetrating> [--age <AGE_YEARS>] [--gcs <GCS_VALUE>]


Example:
bash
python "Trauma Score and Injury Severity Score (TRISS)/scripts/main.py" --patient_id P000116_c7e7481e --iss 48 --mechanism penetrating --age 35 --gcs 10

Note: The --age parameter is optional and serves as a fallback when patient age cannot be retrieved from the EHR. The --gcs parameter is also optional and serves as a fallback/override when the EHR-extracted GCS is unavailable or incorrect (e.g., when the clinical text does not contain explicit GCS descriptions).


## References
- Boyd CR, Tolson MA, Copes WS. Evaluating trauma care: the TRISS method. J Trauma. 1987;27(4):370-378.
- Champion HR, et al. A revision of the Trauma Score. J Trauma. 1989;29(5):623-629.
- MTOS (Major Trauma Outcome Study) coefficients from ACS-COT