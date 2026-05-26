---
name: Corrected Count Increment (CCI) for Platelet Transfusion
description: Calculates CCI to assess platelet transfusion response and detect platelet refractoriness
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: pre_transfusion_plt
    type: integer
    description: Pre-transfusion platelet count in x10^3/µL
  - name: post_transfusion_plt
    type: integer
    description: Post-transfusion platelet count in x10^3/µL
  - name: apheresis_units
    type: integer
    description: Number of single-donor apheresis platelet units transfused
outputs:
  - name: bsa
    type: float
    description: Body surface area in m² (Du Bois formula)
  - name: platelet_increment
    type: integer
    description: Absolute platelet count increment in cells/µL
  - name: cci
    type: float
    description: Corrected Count Increment value
  - name: interpretation
    type: string
    description: Whether the response is adequate or suggests refractoriness
---

# Corrected Count Increment (CCI) for Platelet Transfusion

## Description
The Corrected Count Increment (CCI) is a standardized measure used to evaluate the adequacy of platelet transfusion response. It accounts for body size (via BSA) and the number of platelet units transfused, providing a more accurate assessment than the absolute platelet count increment alone.

## Clinical Use Case
- Assessing platelet transfusion effectiveness 1 hour post-transfusion
- Detecting platelet refractoriness in patients with repeated inadequate responses
- Guiding decisions on additional platelet transfusion vs. workup for immune-mediated platelet destruction
- Differentiating immune vs. non-immune causes of poor platelet response

## Calculation Steps

1. **Calculate BSA** using the Du Bois formula:
   BSA (m²) = 0.007184 × Height(cm)^0.725 × Weight(kg)^0.425

2. **Calculate Platelet Increment**:
   Increment (cells/µL) = (Post-transfusion PLT - Pre-transfusion PLT) × 1000

3. **Calculate CCI**:
   CCI = (Platelet Increment × BSA) / Number of Apheresis Units

## Interpretation
- **CCI ≥ 7,500** at 1 hour post-transfusion → Adequate platelet response
- **CCI < 7,500** at 1 hour post-transfusion → Suggestive of platelet refractoriness
  - Consider immune-mediated causes (HLA/HPA antibodies)
  - Consider non-immune causes (fever, sepsis, DIC, splenomegaly, medications)
  - Workup may include HLA antibody panel, HPA antibody screen

For whole blood-derived platelet pools, divide by the number of pooled units (typically 4-6) instead of apheresis units.

## References
- The AABB Technical Manual
- Slichter SJ. Platelet transfusion therapy. Hematol Oncol Clin North Am. 2007
- Bishop JF et al. The definition of platelet refractoriness. Transfusion. 1990

## How to Run
bash
python "Corrected Count Increment CCI for Platelet Transfusion/scripts/main.py" --patient_id <PATIENT_ID>

