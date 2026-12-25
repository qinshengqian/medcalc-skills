---
name: Canadian Association of Radiologists and Osteoporosis Canada (CAROC) System
description: Assesses 10-year absolute fracture risk in adults aged 50 and over without previous osteoporotic fractures, using age, sex, femoral neck T-score, fragility fracture history, and glucocorticoid use.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: risk_category
    type: string
    description: 10-year fracture risk category (Low <10%, Moderate 10-20%, High >20%)
  - name: basal_risk
    type: string
    description: Basal risk category based on age, sex, and femoral neck T-score before clinical factor adjustments
  - name: fragility_fracture_after_40
    type: boolean
    description: Whether patient has had a fragility fracture after age 40
  - name: prolonged_glucocorticoid_use
    type: boolean
    description: Whether patient is on systemic glucocorticoid therapy for more than 3 months
---

# Canadian Association of Radiologists and Osteoporosis Canada (CAROC) System

## Description
The CAROC System is a validated semiquantitative tool for estimating 10-year absolute fracture risk in women and men aged 50 and over without previous osteoporotic fractures. It was developed by Osteoporosis Canada in association with the Canadian Association of Radiologists and was updated in 2010.

## Clinical Use Case
Used to stratify patients into low, moderate, or high 10-year fracture risk categories to guide treatment decisions. Per Canadian guidelines, pharmacotherapy is recommended for high-risk individuals and suggested for moderate-risk individuals.

## Calculation Steps

### Step 1: Determine Basal Risk Category
Using the patient's sex, age (closest 5-year interval), and femoral neck T-score, look up the basal risk category from the CAROC 2010 lookup tables:

**Women:**
| Age | Low Risk | Moderate Risk | High Risk |
|-----|----------|---------------|----------|
| 50  | Above -2.5 | -2.5 to -3.8 | Below -3.8 |
| 55  | Above -2.5 | -2.5 to -3.8 | Below -3.8 |
| 60  | Above -2.3 | -2.3 to -3.7 | Below -3.7 |
| 65  | Above -1.9 | -1.9 to -3.5 | Below -3.5 |
| 70  | Above -1.7 | -1.7 to -3.2 | Below -3.2 |
| 75  | Above -1.2 | -1.2 to -2.9 | Below -2.9 |
| 80  | Above -0.5 | -0.5 to -2.6 | Below -2.6 |
| 85  | Above +0.1 | +0.1 to -2.2 | Below -2.2 |

**Men:**
| Age | Low Risk | Moderate Risk | High Risk |
|-----|----------|---------------|----------|
| 50  | Above -2.5 | -2.5 to -3.9 | Below -3.9 |
| 55  | Above -2.5 | -2.5 to -3.9 | Below -3.9 |
| 60  | Above -2.5 | -2.5 to -3.7 | Below -3.7 |
| 65  | Above -2.4 | -2.4 to -3.7 | Below -3.7 |
| 70  | Above -2.3 | -2.3 to -3.7 | Below -3.7 |
| 75  | Above -2.3 | -2.3 to -3.8 | Below -3.8 |
| 80  | Above -2.1 | -2.1 to -3.8 | Below -3.8 |
| 85  | Above -2.0 | -2.0 to -3.8 | Below -3.8 |

### Step 2: Override Rule
If any T-score (spine, total hip, or femoral neck) is ≤ -2.5 (osteoporotic range), the patient should be classified as at least moderate risk, regardless of the lookup table result.

### Step 3: Apply Clinical Risk Factor Adjustments
Adjust the risk category upward based on:
1. **Fragility fracture after age 40** (especially vertebral compression fractures): Upgrade risk category by one level
2. **Prolonged systemic glucocorticoid use** (≥3 months cumulative during the preceding year at prednisone equivalent ≥7.5 mg daily): Upgrade risk category by one level
3. **Both factors present**: Patient is automatically classified as HIGH risk, regardless of BMD result

### Step 4: Final Risk Category
The final risk category determines management:
- **Low risk** (<10%): Usually no pharmacologic therapy needed
- **Moderate risk** (10-20%): Consider additional clinical risk factors; may include pharmacologic therapy
- **High risk** (>20%): Pharmacologic therapy recommended

## Interpretation
- Low risk: <10% probability of major osteoporotic fracture over 10 years
- Moderate risk: 10-20% probability of major osteoporotic fracture over 10 years
- High risk: >20% probability of major osteoporotic fracture over 10 years

Major osteoporotic fractures include: proximal femoral (hip), clinical vertebral, forearm, and proximal humeral fractures.

## References
- Lentle B, Cheung AM, Hanley DA, et al. Osteoporosis Canada 2010 Guidelines for the Assessment of Fracture Risk. Can Assoc Radiol J. 2011;62(4):243-250.
- Papaioannou A, Morin S, Cheung AM, et al. 2010 clinical practice guidelines for the diagnosis and management of osteoporosis in Canada. CMAJ. 2010;182:1864-1873.
- Leslie WD, Tsang JF, Lix L. Simplified system for absolute fracture risk assessment: clinical validation in Canadian women. J Bone Miner Res. 2009;24:353-360.

## How to Run
bash
python "Canadian Association of Radiologists and Osteoporosis Canada (CAROC) System/scripts/main.py" --patient_id <PATIENT_ID>
