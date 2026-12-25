---
name: Estimated Average Glucose (eAG) From HbA1C
description: Converts HbA1c percentage to estimated average glucose (eAG) in mg/dL and mmol/L using the ADAG study formula
inputs:
  - name: hba1c
    type: float
    description: HbA1c value in percentage (%)
outputs:
  - name: eAG_mg_dL
    type: float
    description: Estimated Average Glucose in mg/dL
  - name: eAG_mmol_L
    type: float
    description: Estimated Average Glucose in mmol/L
---

# Estimated Average Glucose (eAG) From HbA1C

## Description
This calculator converts a Hemoglobin A1c (HbA1c) value to an Estimated Average Glucose (eAG) value, providing a more intuitive understanding of what the HbA1c means in terms of day-to-day glucose levels.

## Clinical Use Case
Clinicians use eAG to help patients understand what their HbA1c result means in terms of average daily blood glucose. This is particularly useful when:
- Explaining HbA1c results to patients who monitor their blood glucose at home
- Comparing HbA1c results with self-monitored blood glucose (SMBG) readings
- Assessing how far a patient's glucose control is from target
- Evaluating discrepancies between HbA1c and SMBG logs

## Calculation Steps
1. Retrieve the most recent HbA1c value from the patient's laboratory results
2. Apply the ADAG (A1c-Derived Average Glucose) study formula:
   - **eAG (mg/dL) = 28.7 × HbA1c − 46.7**
   - **eAG (mmol/L) = 1.59 × HbA1c − 2.59**
3. Round results to 1 decimal place

## Interpretation
| HbA1c (%) | eAG (mg/dL) | eAG (mmol/L) |
|-----------|-------------|---------------|
| 5.0       | 97          | 5.4           |
| 6.0       | 126         | 7.0           |
| 7.0       | 154         | 8.6           |
| 8.0       | 183         | 10.2          |
| 9.0       | 212         | 11.8          |
| 10.0      | 240         | 13.4          |

- Target HbA1c for most non-pregnant adults: <7.0% (eAG ~154 mg/dL)
- An HbA1c of 8.2% corresponds to an eAG of approximately 189 mg/dL, indicating suboptimal glucose control

## How to Run
bash
python "Estimated Average Glucose (eAG) From HbA1C/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Nathan DM, Kuenen J, Borg R, et al. Translating the A1C Assay Into Estimated Average Glucose Values. Diabetes Care. 2008;31(8):1473-1478. doi:10.2337/dc08-0545
- ADAG (A1c-Derived Average Glucose) Study Group