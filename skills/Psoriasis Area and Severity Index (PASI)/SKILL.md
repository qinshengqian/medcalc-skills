---
name: Psoriasis Area and Severity Index (PASI)
description: Calculates the PASI score to quantify the extent and severity of psoriasis across four body regions (Head/Neck, Upper Limbs, Trunk, Lower Limbs) by grading erythema, induration/thickness, and desquamation/scaling and weighting by area of involvement.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve dermatological examination data from the EHR
outputs:
  - name: pasi_score
    type: float
    description: The total PASI score (range 0-72), with higher scores indicating more severe disease
  - name: severity_class
    type: string
    description: Classification of severity (No disease, Mild, Moderate, Severe)
  - name: region_scores
    type: object
    description: Detailed breakdown of intensity, area, and PASI sub-scores for each body region
---

# Psoriasis Area and Severity Index (PASI)

## Description
The PASI is the gold-standard validated scoring system that quantifies the severity and extent of psoriasis. It assesses three clinical signs (erythema, induration, desquamation) across four body regions, weighted by the proportion of each region affected. The total score ranges from 0 to 72, with higher scores indicating more severe disease.

## Clinical Use Case
The PASI is used to:
- Establish an objective baseline for psoriasis disease burden
- Monitor treatment response over time (PASI 75, PASI 90, PASI 100 response criteria)
- Determine whether disease severity warrants systemic therapy vs. topical management
- Support clinical trial endpoints for psoriasis
- Assess psoriasiform eruptions that contribute to overall dermatologic burden

## Calculation Steps

### Step 1: Assess Three Clinical Signs (0-4 scale each)
For each body region, grade the intensity of:
1. **Erythema** (redness): 0=none, 1=slight, 2=moderate, 3=severe, 4=very severe
2. **Induration** (thickness/elevation): 0=none, 1=slight, 2=moderate, 3=severe, 4=very severe
3. **Desquamation** (scaling): 0=none, 1=slight, 2=moderate, 3=severe, 4=very severe

Sum = Intensity Score (0-12 per region)

### Step 2: Assess Area of Involvement (0-6 scale)
Estimate the percentage of each body region affected by psoriasis:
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
| Head/Neck | 0.1 |
| Upper Limbs | 0.2 |
| Trunk | 0.3 |
| Lower Limbs | 0.4 |

### Step 4: Calculate PASI
PASI = Σ (Intensity Score × Area Score × Region Weight) for all 4 regions

Total PASI range: 0–72

## Interpretation
| Score Range | Severity |
|-------------|----------|
| 0 | No disease |
| < 3 | Mild |
| 3–10 | Moderate |
| 10–20 | Severe |
| > 20 | Very severe |

### Treatment Response Criteria
- **PASI 50**: ≥50% improvement from baseline (minimum clinically meaningful)
- **PASI 75**: ≥75% improvement from baseline (standard efficacy endpoint)
- **PASI 90**: ≥90% improvement from baseline (stringent efficacy endpoint)
- **PASI 100**: Complete clearance

## How to Run
bash
python "Psoriasis Area and Severity Index (PASI)/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the examination_report table for dermatological findings
2. Parse psoriasis-specific data (erythema, thickness/induration, scaling/desquamation) severity (0-4) and area involvement for each body region
3. Calculate the PASI score and severity classification
4. Output the detailed regional breakdown and total score

## References
- Fredriksson T, Pettersson U. Severe psoriasis—oral therapy with a new retinoid. Dermatologica. 1978;157(4):238-244.
- Langley RG, et al. Psoriasis: epidemiology, clinical features, and quality of life. Ann Rheum Dis. 2005;64(suppl 2):ii18-ii23.
- Carlin CS, et al. A 50% reduction in the Psoriasis Area and Severity Index (PASI 50) is a clinically significant endpoint in moderate to severe psoriasis. J Am Acad Dermatol. 2004.
- Menter A, et al. Guidelines of care for the management and treatment of psoriasis with topical therapies. J Am Acad Dermatol. 2021.