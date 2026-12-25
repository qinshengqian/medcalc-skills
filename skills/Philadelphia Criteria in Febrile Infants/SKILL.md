---
name: Philadelphia Criteria in Febrile Infants
description: Identify febrile infants aged 29-56 days who are at low risk for serious bacterial infection (SBI) using the Philadelphia Criteria
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: age_criteria
    type: boolean
    description: Whether infant age is between 29-56 days inclusive
  - name: fever_criteria
    type: boolean
    description: Whether rectal temperature is >= 38.2 degrees Celsius
  - name: well_appearing
    type: boolean
    description: Whether the infant appears well on clinical assessment
  - name: reassuring_exam
    type: boolean
    description: Whether the physical examination is reassuring
  - name: wbc_reassuring
    type: boolean
    description: Whether WBC count is < 15,000/mm³
  - name: band_neutrophil_ratio_reassuring
    type: boolean
    description: Whether band-to-neutrophil ratio is < 0.2
  - name: urinalysis_reassuring
    type: boolean
    description: Whether urinalysis shows < 10 WBC/hpf and negative Gram stain
  - name: csf_reassuring
    type: boolean
    description: Whether CSF shows < 8 WBC/mm³ and negative Gram stain
  - name: cxr_reassuring
    type: boolean
    description: Whether chest X-ray shows no infiltrate (if obtained)
  - name: stool_reassuring
    type: boolean
    description: Whether stool shows no blood and few/no fecal leukocytes (if indicated)
  - name: all_criteria_met
    type: boolean
    description: Whether all Philadelphia Criteria are met for low-risk classification
  - name: risk_category
    type: string
    description: "Low Risk for SBI" or "Higher Risk for SBI"
---

# Philadelphia Criteria in Febrile Infants

## Description
The Philadelphia Criteria are a validated clinical decision rule used to identify febrile infants aged 29-56 days who are at low risk for serious bacterial infection (SBI). The criteria were developed by Baker et al. (1993) in a study of 747 febrile infants presenting to the emergency department. Infants meeting all low-risk criteria had a very low probability of SBI (sensitivity 98%, specificity 42%).

## Clinical Use Case
This calculator is used in the emergency department or clinical setting when evaluating well-appearing febrile infants between 29 and 56 days of age. It helps determine whether an infant can be safely managed as an outpatient without empiric antibiotics, provided all low-risk criteria are met and close follow-up at 24 and 48 hours is arranged.

## Calculation Steps
1. **Verify age**: Confirm the infant is ≥ 29 days and < 57 days old
2. **Confirm fever**: Rectal temperature ≥ 38.2°C measured in the ED
3. **Assess clinical appearance**: Infant must appear well on examination
4. **Assess physical examination**: No focal findings of infection; reassuring examination
5. **Evaluate laboratory parameters**:
   - WBC < 15,000/mm³
   - Band-to-Neutrophil ratio < 0.2
   - Urinalysis < 10 WBC/hpf AND negative Gram stain
   - CSF < 8 WBC/mm³ AND negative Gram stain
   - Chest X-ray with no infiltrate (if obtained)
   - Stool without blood and few/no fecal leukocytes on smear (if indicated)
6. **Determine risk**: All criteria must be met for low-risk classification. Failure of any single criterion classifies the infant as higher risk for SBI.

## Interpretation
- **Low Risk (all criteria met)**: Infant may be discharged without antibiotics with close follow-up at 24 and 48 hours. The Philadelphia Criteria have a 98% sensitivity for identifying SBI.
- **Higher Risk (any criterion failed)**: Infant should be admitted with empiric antibiotics. In the original study, 14% of higher-risk infants had SBI on culture.
- **Missing data**: If any required laboratory parameter (urinalysis, CSF) is not available, the criterion cannot be confirmed as reassuring, and the infant should be classified as higher risk pending results.

## References
Baker M.D., Bell L.M., Avner J.R. Outpatient management without antibiotics of fever in selected infants. New England Journal of Medicine 1993 November 11, 329(20):1437-41.

## How to Run
bash
python "Philadelphia Criteria in Febrile Infants/scripts/main.py" --patient_id <PATIENT_ID>
