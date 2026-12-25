---
name: Eczema Area and Severity Index (EASI)
description: Calculates the EASI score to quantify the extent and intensity of atopic dermatitis/eczema across four body regions (Head/Neck, Upper Limbs, Trunk, Lower Limbs) by grading erythema, induration/papulation, excoriation, and lichenification and weighting by area of involvement.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve dermatological examination data from the EHR
outputs:
  - name: easi_score
    type: float
    description: The total EASI score (range 0-72), with higher scores indicating more severe disease
  - name: severity_class
    type: string
    description: Classification of severity (Clear, Almost clear, Mild, Moderate, Severe, Very severe)
  - name: region_scores
    type: object
    description: Detailed breakdown of intensity, area, and EASI sub-scores for each body region
---

# Eczema Area and Severity Index (EASI)

## Description
The EASI is a validated scoring system that quantifies the severity and extent of atopic dermatitis. It assesses four clinical signs across four body regions, weighted by the proportion of each region affected. The total score ranges from 0 to 72, with higher scores indicating more severe disease.

## Clinical Use Case
The EASI is used to:
- Establish an objective baseline for eczema disease burden
- Monitor treatment response over time
- Determine whether disease severity warrants systemic therapy vs. topical management
- Support clinical trial endpoints for atopic dermatitis

## Calculation Steps

### Step 1: Assess Four Clinical Signs (0-3 scale each)
For each body region, grade the intensity of:
1. **Erythema** (redness): 0=none, 1=mild, 2=moderate, 3=severe
2. **Induration/Papulation** (thickness): 0=none, 1=mild, 2=moderate, 3=severe
3. **Excoriation** (scratching): 0=none, 1=mild, 2=moderate, 3=severe
4. **Lichenification** (thickening): 0=none, 1=mild, 2=moderate, 3=severe

Sum = Intensity Score (0-12 per region)

### Step 2: Assess Area of Involvement (0-6 scale)
Estimate the percentage of each body region affected by eczema:
- 0% → score 0
- 1-9% → score 1
- 10-29% → score 2
- 30-49% → score 3
- 50-69% → score 4
- 70-89% → score 5
- 90-100% → score 6

### Step 3: Apply Region Weights
| Region | Weight |
|--------|--------|
| Head/Neck (age ≥8 years) | 0.1 |
| Upper Limbs | 0.2 |
| Trunk | 0.3 |
| Lower Limbs | 0.4 |

### Step 4: Calculate EASI
EASI = Σ (Intensity Score × Area Score × Region Weight) for all 4 regions

Total EASI range: 0–72

## Interpretation
| Score Range | Severity |
|-------------|----------|
| 0 | Clear |
| 0.1–1.0 | Almost clear |
| 1.1–3.0 | Mild |
| 3.1–6.0 | Moderate |
| 6.1–22.9 | Severe |
| 23.0–72.0 | Very severe |

## How to Run
bash
python "Eczema Area and Severity Index (EASI)/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the examination_report table for dermatological findings
2. Parse erythema, induration, excoriation, lichenification severity (0-3) and area involvement for each body region
3. Calculate the EASI score and severity classification
4. Output the detailed regional breakdown and total score

## References
- Hanifin JM, et al. The Eczema Area and Severity Index (EASI): assessment of reliability in atopic dermatitis. Exp Dermatol. 2001.
- Leshem YA, et al. What the Eczema Area and Severity Index score tells us about the severity of atopic dermatitis. J Am Acad Dermatol. 2020.
- Chopra R, et al. Severity strata for Eczema Area and Severity Index (EASI). J Am Acad Dermatol. 2017.