---
name: Thrombosis Risk Prediction Following Cast Immobilization (TRiP(cast)) Score
description: Predicts 3-month risk of VTE in adult patients with lower limb trauma requiring cast immobilization.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: trip_cast_score
    type: integer
    description: Total TRiP(cast) Score (sum of all component points)
  - name: risk_category
    type: string
    description: Risk category based on score (Low risk <7, High risk >=7)
---

# Thrombosis Risk Prediction Following Cast Immobilization (TRiP(cast)) Score

## Description
The TRiP(cast) Score predicts the 3-month risk of venous thromboembolism (VTE) in adult patients with lower limb trauma who require cast immobilization. It integrates trauma severity, type of immobilization, and patient-specific risk factors into a single numerical score.

## Clinical Use Case
This score is used when evaluating adult patients with lower extremity trauma who are being immobilized in a cast or brace, to determine whether pharmacologic VTE prophylaxis should be initiated alongside mechanical prophylaxis. It is particularly useful for orthopedic and emergency medicine clinicians deciding on preoperative and perioperative clot prevention strategies.

## Calculation Steps
The TRiP(cast) Score is the sum of the following components:

### Trauma (choose the most severe)
- **Low-risk trauma** (+1): Single malleolar ankle fracture, patellar dislocation, (meta)tarsal bone(s) or forefoot fracture, non-severe knee/ankle sprain (grade 1-2), significant muscle injury
- **Intermediate-risk trauma** (+2): Bi/trimalleolar ankle fracture, patellar fracture, ankle dislocation, Lisfranc injury, severe knee sprain (with edema/hemarthrosis), severe ankle sprain (grade 3)
- **High-risk trauma** (+3): Fibula and/or tibia shaft fracture, tibial plateau fracture, Achilles tendon rupture

### Immobilization
- Other cast or bracing with plantar support (0)
- Foot cast (ankle free) or any semi-rigid without plantar support (+1)
- Lower-leg cast (+2)
- Upper-leg cast (+3)

### Age
- <35 years (0)
- ≥35 and <55 years (+1)
- ≥55 and <75 years (+2)
- ≥75 years (+3)

### Sex
- Female (0)
- Male (+1)

### BMI
- <25 kg/m² (0)
- ≥25 and <35 kg/m² (+1)
- ≥35 kg/m² (+2)

### Family history of VTE (first-degree relative)
- No (0), Yes (+2)

### Personal history of VTE or known major thrombophilia
- No (0), Yes (+4)

### Current use of oral contraceptives or estrogenic hormone therapy
- No (0), Yes (+4)

### Cancer diagnosis within the past 5 years
- No (0), Yes (+3)

### Pregnancy or puerperium
- No (0), Yes (+3)

### Other immobilization within the past 3 months
(Hospital admission, bedridden or flight >6 hours, and/or lower limb paralysis)
- No (0), Yes (+2)

### Surgery within the past 3 months
- No (0), Yes (+2)

### Comorbidity
(Heart failure, rheumatoid arthritis, chronic kidney disease, COPD, and/or IBD)
- No (0), Yes (+1)

### Chronic venous insufficiency (varicose veins)
- No (0), Yes (+1)

## Interpretation
- **Score <7**: Low 3-month risk of VTE (~0.7%)
- **Score ≥7**: High 3-month risk of VTE (~2.7%); anticoagulation therapy should be considered after risk-benefit discussion

## How to Run
bash
python "Thrombosis Risk Prediction Following Cast Immobilization TRiP(cast) Score/scripts/main.py" --patient_id <PATIENT_ID>

## Data Sources
The calculator queries the following EHR tables:
- `patient_information` - demographics (age, sex)
- `admission_record` - clinical history, PMH, diagnosis
- `diagnostic_record` - diagnosis codes for trauma and comorbidity detection
- `examination_report` - exam findings for age verification
- `laboratory_result` - lab values
- `order_inpatient` - cast type and surgery orders (critical for immobilization scoring and recent surgery detection)


## References
1. Nemeth B, et al. Venous thrombosis risk after cast immobilization of the lower extremity: derivation and validation of a clinical prediction score (L-TRiP(cast)). PLoS Med. 2015;12(9):e1001899.
2. Douillet D, et al. TRiP(cast) score & thrombosis risk for lower limb immobilization. Lancet. 2025.
3. MDCalc: https://www.mdcalc.com/calc/10516/thrombosis-risk-prediction-cast-immobilization-trip-cast-score