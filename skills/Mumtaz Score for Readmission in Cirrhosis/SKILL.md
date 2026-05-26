---
name: Mumtaz Score for Readmission in Cirrhosis
description: Predicts 30-day readmission risk in patients with decompensated cirrhosis at the time of hospital discharge.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: mumtaz_score
    type: integer
    description: Total Mumtaz readmission risk score (range -10 to +47)
  - name: risk_category
    type: string
    description: Qualitative readmission risk category (low, intermediate, or high)
---

# Mumtaz Score for Readmission in Cirrhosis

## Description
The Mumtaz Readmission Risk Score (MRRS) predicts 30-day readmission risk in patients with decompensated cirrhosis at the time of hospital discharge. It was developed and validated using the Nationwide Readmissions Database (NRD) and is intended to guide discharge planning and transitional care management.

## Clinical Use Case
Use in patients >18 years old with decompensated cirrhosis at the time of discharge. Do NOT use in patients on mechanical ventilation, under palliative care consult, status post liver transplant, or admitted electively for any reason. Use variables from the index admission.

## Calculation Steps
The score is computed by summing points across 11 variables:

| Variable | Criteria | Points |
|---|---|---|
| Age | 18–39 years | +7 |
| | 40–64 years | +4 |
| | ≥65 years | 0 |
| Primary payer | Medicare | +4 |
| | Medicaid | +5 |
| | Private insurance | 0 |
| | Self-pay | -3 |
| | No charge or other | -1 |
| Elixhauser Comorbidity Index | ≥3 comorbidities | +2 |
| | <3 comorbidities | 0 |
| Non-alcoholic etiology | Yes | +2 |
| | No | 0 |
| Ascites | Yes | +5 |
| | No | 0 |
| Hepatic encephalopathy | Yes | +4 |
| | No | 0 |
| Variceal bleeding | Yes | -7 |
| | No | 0 |
| Hepatocellular carcinoma | Yes | +3 |
| | No | 0 |
| Paracentesis during admission | Yes | +4 |
| | No | 0 |
| Hemodialysis during admission | Yes | +7 |
| | No | 0 |
| Disposition | Routine | 0 |
| | Transfer | -1 |
| | Home health care | +1 |
| | Against medical advice | +10 |

## Interpretation
- Higher scores indicate greater 30-day readmission risk.
- Low-risk patients have a <20% probability of 30-day readmission.
- High-risk patients should receive careful discharge planning with focus on transitional care management (TCM), including a TCM phone call or visit within 7 days, social worker support, and comprehensive education.

## Data Sources (EHR)
- **patient_information**: demographics (birth_date for age calculation)
- **visit_inpatient**: patient_age, admission/discharge context
- **admission_record**: personal_history (primary payer, disposition), past_medical_history, discharge_diagnosis
- **diagnostic_record**: comorbidities (Elixhauser conditions), decompensation features (ascites, HE, variceal bleeding, HCC), etiology (NASH/alcoholic)
- **order_inpatient**: paracentesis, hemodialysis procedures

## How to Run
bash
python "Mumtaz Score for Readmission in Cirrhosis/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Mumtaz K, et al. Validation of Risk Score in Predicting Early Readmissions in Decompensated Cirrhotic Patients: A Model Based on the Administrative Database. Hepatology. 2019;68(Suppl 1):30218583.
- Pusateri A, et al. Role of Prospective Interventions and Validation of Mumtaz Readmission Risk Score. Am J Gastroenterol. 2021;116:S1094.