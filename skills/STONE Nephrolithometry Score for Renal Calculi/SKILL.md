---
name: STONE Nephrolithometry Score for Renal Calculi
description: Predicts severity and stone-free probability of kidney stone based on radiological criteria (Stone size, Tract length, Obstruction, Number of calyces, Essence/density).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: stone_score
    type: integer
    description: Total STONE Nephrolithometry Score (range 5-13, higher = more complex)
  - name: stone_size_score
    type: integer
    description: Points for stone size in mm²
  - name: tract_length_score
    type: integer
    description: Points for skin-to-stone distance in mm
  - name: obstruction_score
    type: integer
    description: Points for hydronephrosis severity
  - name: num_calyces_score
    type: integer
    description: Points for number of calyces involved
  - name: essence_score
    type: integer
    description: Points for stone density in Hounsfield units
---

# STONE Nephrolithometry Score for Renal Calculi

## Description
The STONE Nephrolithometry Score is a radiological scoring system that quantifies kidney stone complexity based on five CT-derived parameters. It is used to predict the probability of being stone-free after percutaneous nephrolithotomy (PCNL) and to help manage patient expectations regarding the need for additional interventions.

## Clinical Use Case
This score is used when evaluating patients with renal calculi who are being considered for surgical intervention, particularly PCNL. It helps clinicians:
- Assess stone complexity preoperatively
- Predict stone-free rates after PCNL
- Counsel patients on the likelihood of needing additional procedures
- Guide treatment planning and follow-up intensity

## Calculation Steps
The STONE score is the sum of five components:

### 1. Stone Size (S) — measured as length × width in mm²
| Area (mm²) | Points |
|---|---|
| 0–399 | 1 |
| 400–799 | 2 |
| 800–1599 | 3 |
| >1600 | 4 |

### 2. Tract Length (T) — distance from stone center to skin (mm)
| Tract Length (mm) | Points |
|---|---|
| ≤100 | 1 |
| >100 | 2 |

### 3. Obstruction (O) — hydronephrosis severity
| Hydronephrosis | Points |
|---|---|
| No or mild | 1 |
| Moderate or severe | 2 |

### 4. Number of Calyces Involved (N)
| Calyces | Points |
|---|---|
| 1–2 | 1 |
| 3 | 2 |
| Full staghorn | 3 |

### 5. Essence (E) — stone density in Hounsfield Units (HU)
| Density (HU) | Points |
|---|---|
| ≤950 | 1 |
| >950 | 2 |

**Total Score = S + T + O + N + E** (range: 5–13)

## Interpretation
- **Score 5–6**: Low complexity — highest stone-free rates after PCNL
- **Score 7–8**: Moderate complexity — intermediate stone-free rates
- **Score 9–13**: High complexity — lower stone-free rates; patients should be counseled about possible need for additional interventions

Higher scores indicate more complex stone disease and lower probability of being stone-free after a single PCNL procedure.

## How to Run

python STONE Nephrolithometry Score for Renal Calculi/scripts/main.py --patient_id <PATIENT_ID>


## References
- Okhunov Z, Friedlander JI, George AK, et al. S.T.O.N.E. nephrolithometry: novel surgical classification system for kidney calculi. Urology. 2013;81(6):1154-1159.
- Noureldin YA, Elkoushy MA, Andonian S. External validation of the S.T.O.N.E. nephrolithometry score. J Endourol. 2015;29(6):694-698.