---
name: Swede Score
description: Colposcopically predicts high-grade lesions (HGL) in histology by scoring five colposcopic features.
inputs:
  - name: acetowhitening
    type: string
    description: Degree of acetowhite uptake (none/transparent, shady/milky, distinct opaque white)
  - name: margins_surface
    type: string
    description: Lesion margin and surface characteristics (diffuse, sharp but irregular, sharp and even with surface-level change/cuffing)
  - name: vessels
    type: string
    description: Vascular pattern observed (fine/regular, absent, coarse/atypical)
  - name: lesion_size
    type: string
    description: Size and extent of lesion (<5mm, 5-15mm or 2 quadrants, >15mm or 3-4 quadrants or endocervically undefined)
  - name: iodine_staining
    type: string
    description: Iodine uptake pattern (brown, faintly/patchy yellow, distinct yellow)
outputs:
  - name: swede_score
    type: integer
    description: Total Swede Score ranging from 0 to 10
---

# Swede Score

## Description
The Swede Score is a colposcopic scoring system that predicts high-grade lesions (HGL) in histology. It assigns a score of 0, 1, or 2 to each of five colposcopic characteristics, yielding a total score ranging from 0 to 10.

## Clinical Use Case
Used during colposcopic examination to quantify the likelihood of high-grade cervical disease (CIN2+) or invasive cancer based on visual assessment of acetowhitening, lesion margins, vascular patterns, lesion size, and iodine staining.

## Calculation Steps
Score each of the five features as follows:

### Aceto Uptake
- 0: None or transparent
- 1: Shady, milky (not transparent, not opaque)
- 2: Distinct, opaque white

### Margins/Surface
- 0: Diffuse
- 1: Sharp but irregular, jagged, "geographical" satellites
- 2: Sharp and even, difference in surface level including "cuffing"

### Vessels
- 0: Fine, regular
- 1: Absent
- 2: Coarse or atypical

### Lesion Size
- 0: <5 mm
- 1: 5-15 mm or 2 quadrants
- 2: >15 mm or 3-4 quadrants or endocervically undefined

### Iodine Staining
- 0: Brown (normal iodine uptake)
- 1: Faintly or patchy yellow
- 2: Distinct yellow

Sum all five component scores to obtain the total Swede Score (0–10).

## Interpretation
- **Score < 4**: Low suspicion for high-grade disease; consider biopsy based on clinical suspicion
- **Score ≥ 4–5**: Biopsy recommended (cutoff support is tenuous; some experts recommend biopsies regardless of score)
- **Score ≥ 8**: Immediate excisional treatment during the diagnostic examination may be considered; factor in previous smear results
- **Score 10**: Maximum score; very high likelihood of high-grade lesion or invasive cancer

## References
- Strander B, et al. The Swede Score: evaluation of a scoring system for colposcopic assessment. J Low Genit Tract Dis. 2010;14(4):301-306.
- Bowring J, et al. The Swede score: evaluation of a scoring system for colposcopic assessment. J Low Genit Tract Dis. 2010.
- MDcalc: https://www.mdcalc.com/calc/10531/swede-score

## How to Run
bash
python Swede\ Score/scripts/main.py --patient_id <PATIENT_ID>
