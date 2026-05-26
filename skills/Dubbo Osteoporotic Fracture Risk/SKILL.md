---
name: Dubbo Osteoporotic Fracture Risk
description: Estimates 5-year and 10-year absolute risk of any osteoporotic fracture and hip fracture based on age, sex, BMD (T-score), prior fractures, and falls history using the Garvan/Dubbo nomogram.
inputs:
  - name: age
    type: integer
    description: Patient age in years (60+ recommended for validated results)
  - name: sex
    type: string
    description: Patient sex (Male or Female)
  - name: t_score
    type: float
    description: Femoral neck T-score from DXA
  - name: prior_fractures
    type: integer
    description: Number of fragility fractures since age 50
  - name: falls_last_12m
    type: integer
    description: Number of falls in the past 12 months
outputs:
  - name: risk_5yr_any
    type: float
    description: 5-year risk of any osteoporotic fracture (%)
  - name: risk_10yr_any
    type: float
    description: 10-year risk of any osteoporotic fracture (%)
  - name: risk_5yr_hip
    type: float
    description: 5-year risk of hip fracture (%)
  - name: risk_10yr_hip
    type: float
    description: 10-year risk of hip fracture (%)
---

# Dubbo Osteoporotic Fracture Risk

## Description
The Dubbo Osteoporotic Fracture Risk Calculator (also known as the Garvan Fracture Risk Calculator) estimates the 5-year and 10-year absolute risk of any osteoporotic fracture and hip fracture for individuals. It was developed from the Dubbo Osteoporosis Epidemiology Study (DOES) conducted in Australia.

## Clinical Use Case
Used to assess fracture risk in men and women, particularly those with osteopenia or osteoporosis, to guide treatment decisions. Unlike FRAX, it does not account for competing risk of death but provides simple, validated estimates.

## Calculation Steps
1. Retrieve patient demographics: age, sex
2. Retrieve femoral neck T-score from DXA
3. Record number of prior fragility fractures since age 50
4. Record number of falls in the past 12 months
5. Convert T-score to BMD using reference values (LUNAR Caucasian database)
6. Compute linear predictor using Cox model beta coefficients (separate for men/women, any/hip fracture)
7. Apply baseline survival function to compute absolute fracture risk

## Key Model Parameters (Cox PH Model)
- **Men - Any fracture**: Age (HR 1.67/5yr), Prior fracture (HR 2.92/fracture), Falls (HR 1.38/fall), BMD (HR 1.62/0.12 g/cm² decrease)
- **Men - Hip fracture**: Age (HR 2.31/5yr), Prior fracture (HR 4.23/fracture), Falls (HR 1.40/fall), BMD (HR 2.61/0.12 g/cm² decrease)
- **Women - Any fracture**: Age (HR 1.43/5yr), Prior fracture (HR 2.06/fracture), Falls (HR 1.23/fall), BMD (HR 1.68/0.12 g/cm² decrease)
- **Women - Hip fracture**: Age (HR 1.95/5yr), Prior fracture (HR 2.89/fracture), Falls (HR 1.42/fall), BMD (HR 2.62/0.12 g/cm² decrease)

## Interpretation
- **10-year any fracture risk ≥20%**: High risk - consider pharmacologic intervention
- **10-year hip fracture risk ≥3%**: High risk - consider pharmacologic intervention
- **10-year any fracture risk 10-20%**: Moderate risk - clinical judgment
- **10-year any fracture risk <10%**: Low risk - lifestyle measures and monitoring

## Limitations
- Originally developed for individuals aged 60+; results for younger patients should be interpreted with caution
- Does not account for competing risk of death (unlike FRAX)
- Does not include inflammatory arthritis, glucocorticoid use, or other secondary causes
- Does not incorporate detailed fall risk assessments beyond simple fall count

## References
- Nguyen ND, Frost SA, Center JR, Eisman JA, Nguyen TV. Development of a nomogram for individualizing hip fracture risk in men and women. Osteoporos Int. 2007;18(8):1109-1117.
- Nguyen ND, Frost SA, Center JR, Eisman JA, Nguyen TV. Development of prognostic nomograms for individualizing 5-year and 10-year fracture risks. Osteoporos Int. 2008;19(10):1431-1444.

## How to Run
bash
python "Dubbo Osteoporotic Fracture Risk/scripts/main.py" --patient_id <PATIENT_ID>
