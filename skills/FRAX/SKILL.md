---
name: FRAX Fracture Risk Assessment Tool
description: Estimates 10-year probability of hip fracture and major osteoporotic fracture based on clinical risk factors and femoral neck BMD
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: hip_fracture_probability
    type: float
    description: 10-year probability of hip fracture (%)
  - name: major_osteoporotic_fracture_probability
    type: float
    description: 10-year probability of major osteoporotic fracture (%)
---

# FRAX Fracture Risk Assessment Tool

## Description
The FRAX (Fracture Risk Assessment) tool estimates the 10-year probability of hip fracture and major osteoporotic fracture (clinical spine, forearm, hip, or humerus) in postmenopausal women and men aged 40-90 years. It integrates clinical risk factors with optional femoral neck BMD measurements, calibrated to country-specific epidemiology.

## Clinical Use Case
FRAX is used to guide treatment decisions for osteoporosis in patients with osteopenia (T-score between -1.0 and -2.5). The US National Osteoporosis Foundation recommends pharmacologic treatment if the 10-year hip fracture probability is ≥3% or the 10-year major osteoporotic fracture probability is ≥20%.

## Calculation Steps
1. Query the EHR for patient demographics (age, sex, ethnicity), height, weight, diagnoses, medications, and DEXA results
2. Calculate BMI from height and weight
3. Determine FRAX clinical risk factors from diagnostic records and medication list:
   - Previous fragility fracture
   - Parent fractured hip
   - Current smoking
   - Glucocorticoid use (≥5 mg prednisolone daily for ≥3 months)
   - Rheumatoid arthritis
   - Secondary osteoporosis (excluded when BMD is entered per FRAX algorithm)
   - Alcohol ≥3 units/day
4. Extract femoral neck T-score from DEXA/bone densitometry reports
5. Estimate 10-year fracture probabilities using a log-linear model based on published FRAX reference data and reverse-engineering literature

## Interpretation
- **Hip fracture probability ≥3%**: Exceeds NOF treatment threshold; consider pharmacologic intervention
- **Major osteoporotic fracture probability ≥20%**: Exceeds NOF treatment threshold; consider pharmacologic intervention
- For patients already on osteoporosis treatment, FRAX may overestimate risk as it is calibrated for untreated individuals
- FRAX does not incorporate fall history; clinical judgment should supplement FRAX for patients with elevated fall risk

## Important Notes
- The FRAX algorithm is proprietary and the exact calculation is not publicly available
- This implementation provides estimates based on published reference data and the reverse-engineering literature (Allbritton-King et al., Bone 2022)
- When BMD is entered, secondary osteoporosis is excluded from the FRAX algorithm per published methodology
- For US Caucasian women age >70 with parental hip fracture, >99% exceed the 3% hip fracture treatment threshold

## References
- Kanis JA et al. FRAX and the assessment of fracture probability. Osteoporos Int. 2009
- Allbritton-King JD et al. Reverse Engineering the FRAX Algorithm. Bone. 2022;159:116376
- National Osteoporosis Foundation. Clinician's Guide to Prevention and Treatment of Osteoporosis. 2022

## How to Run
bash
python FRAX/scripts/main.py --patient_id <PATIENT_ID>
