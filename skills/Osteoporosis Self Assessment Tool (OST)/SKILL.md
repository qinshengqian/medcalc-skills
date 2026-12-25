---
name: Osteoporosis Self Assessment Tool (OST)
description: A simple screening tool to identify postmenopausal women at risk for osteoporosis based on age and weight.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: weight
    type: float
    description: Patient weight in kilograms
outputs:
  - name: ost_score
    type: float
    description: The OST score calculated as weight minus age
  - name: risk_category
    type: string
    description: Risk category - Low (OST > -1), Moderate (OST -4 to -1), High (OST < -4)
---

# Osteoporosis Self Assessment Tool (OST)

## Description
The Osteoporosis Self-Assessment Tool (OST) is a simple, validated screening instrument designed to identify postmenopausal women who may be at risk for osteoporosis and would benefit from bone mineral density (BMD) testing. It uses only two readily available clinical variables: age and weight.

## Clinical Use Case
The OST is used in primary care and orthopedic settings as an initial screening step for postmenopausal women to determine who should be referred for dual-energy X-ray absorptiometry (DXA) scanning. It is particularly useful as a quick, cost-free triage tool before more detailed workup.

## Calculation Steps
1. Obtain the patient's age in years and weight in kilograms.
2. Calculate the OST score using the formula: **OST = Weight (kg) - Age (years)**
3. Categorize the risk based on the score:
   - **Low risk**: OST > -1
   - **Moderate risk**: OST between -4 and -1 (inclusive)
   - **High risk**: OST < -4

## Interpretation
- **Low risk (OST > -1)**: Low probability of osteoporosis. BMD testing may not be immediately necessary, but clinical judgment should still apply.
- **Moderate risk (OST -4 to -1)**: Intermediate probability of osteoporosis. Consider BMD testing to further evaluate.
- **High risk (OST < -4)**: High probability of osteoporosis. BMD testing is strongly recommended.

## How to Run

python "Osteoporosis Self Assessment Tool (OST)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Koh LK, Sedrine WB, Torralba TP, et al. A simple tool to identify Asian women at increased risk of osteoporosis. Osteoporos Int. 2001;12(8):699-705.
- Adler RA, Tran MT, Petkov VI. Performance of the Osteoporosis Self-assessment Screening Tool for osteoporosis in American men. Mayo Clin Proc. 2003;78(6):723-727.