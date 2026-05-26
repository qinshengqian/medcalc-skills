---
name: Absolute Neutrophil Count (ANC)
description: Calculates ANC from WBC count and differential (neutrophils % and bands %), and grades the severity of neutropenia
inputs:
  - name: wbc
    type: float
    description: White blood cell count in x10^3/µL
  - name: neutrophils_percent
    type: float
    description: Percentage of segmented neutrophils
  - name: bands_percent
    type: float
    description: Percentage of band neutrophils
outputs:
  - name: anc
    type: float
    description: Absolute neutrophil count in x10^3/µL
  - name: anc_cells
    type: float
    description: Absolute neutrophil count in cells/µL
  - name: severity_grade
    type: string
    description: Severity grade of neutropenia (Normal, Mild, Moderate, Severe, Very Severe)
---

# Absolute Neutrophil Count (ANC)

## Description
The Absolute Neutrophil Count (ANC) is a measure of the number of neutrophils (segmented neutrophils + band forms) in the blood. It is a critical laboratory value used to assess a patient's risk of infection, particularly in the context of chemotherapy-induced neutropenia and febrile neutropenia.

## Clinical Use Case
- Assessing risk of infection in patients on cytotoxic chemotherapy
- Diagnosing febrile neutropenia (ANC < 500 cells/µL with fever ≥ 38.3°C single or ≥ 38.0°C sustained)
- Guiding decisions about empiric antibiotic therapy
- Monitoring myelosuppression during chemotherapy
- Determining eligibility for growth factor (G-CSF) support

## Calculation Steps
1. Obtain the total WBC count (x10^3/µL)
2. Obtain the neutrophil differential: segmented neutrophils (%) and band neutrophils (%)
3. Calculate ANC = WBC × (Neutrophils% + Bands%) / 100
4. Result is in x10^3/µL; multiply by 1000 to convert to cells/µL

## Interpretation
| ANC (cells/µL) | Severity Grade | Clinical Significance |
|-----------------|----------------|----------------------|
| ≥ 1500 | Normal | No increased infection risk |
| 1000–1499 | Mild neutropenia | Minimal increased infection risk |
| 500–999 | Moderate neutropenia | Moderate infection risk |
| < 500 | Severe neutropenia | Significant infection risk; meets febrile neutropenia criteria if febrile |
| < 100 | Very severe (profound) neutropenia | Extremely high infection risk; medical emergency if febrile |

### Febrile Neutropenia Criteria
- ANC < 500 cells/µL (or expected to decline to < 500 within 48 hours)
- AND fever: single oral temperature ≥ 38.3°C (101°F) OR sustained temperature ≥ 38.0°C (100.4°F) over 1 hour

## References
- American Society of Clinical Oncology (ASCO) Guidelines on White Blood Cell Growth Factors
- National Comprehensive Cancer Network (NCCN) Guidelines for Myeloid Growth Factors
- Freifeld AG, et al. Clinical Practice Guideline for the Use of Antimicrobial Agents in Neutropenic Patients with Cancer. Clin Infect Dis. 2011;52(4):e56-e93.

## How to Run
bash
python "Absolute Neutrophil Count (ANC)/scripts/main.py" --patient_id <PATIENT_ID>
