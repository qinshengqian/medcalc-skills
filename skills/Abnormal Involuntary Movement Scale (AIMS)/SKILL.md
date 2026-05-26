---
name: Abnormal Involuntary Movement Scale (AIMS)
description: Structured 12-item examination scale to assess abnormal involuntary movements (tardive dyskinesia) in patients on dopamine-blocking agents
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: facial_oral_items
    type: object
    description: Scores for facial and oral movement items (1-7)
  - name: extremity_items
    type: object
    description: Scores for extremity movement items (8-9)
  - name: trunk_item
    type: integer
    description: Score for trunk movement item (10)
  - name: global_severity
    type: integer
    description: Global severity of dyskinesia (0=none to 4=severe)
  - name: global_improvement
    type: integer
    description: Global improvement from prior exam (0=very much improved to 6=very much worse)
  - name: dental_problems
    type: boolean
    description: Whether dental problems or dentures are present
  - name: total_score
    type: integer
    description: Sum of items 1-10 (range 0-40)
  - name: interpretation
    type: string
    description: Clinical interpretation of AIMS results
---

# Abnormal Involuntary Movement Scale (AIMS)

## Description
The Abnormal Involuntary Movement Scale (AIMS) is a standardized rating instrument developed by the National Institute of Mental Health (NIMH) to detect and quantify dyskinesias, particularly tardive dyskinesia, in patients receiving dopamine-blocking agents (antipsychotics, metoclopramide, etc.).

## Clinical Use Case
- Screening for tardive dyskinesia in patients on chronic antipsychotic therapy
- Monitoring progression or improvement of dyskinetic movements over time
- Documenting movement disorders as adverse effects of psychotropic medications
- Required by FDA for clinical trials involving antipsychotics

## Calculation Steps

### Examination Procedure
1. **Observe patient at rest** (hands in lap, feet on floor)
2. **Ask about dental/oral issues** (dentures, tooth problems)
3. **Examine facial/oral region**: lips, jaw, tongue at rest and during inspection
4. **Examine extremities**: upper and lower limbs at rest and during activation maneuvers
5. **Examine trunk**: neck, shoulders, hips
6. **Observe patient during activation**: finger taps, grip strength, mouth opening

### Scoring (Items 1-10 rated 0-4)
- **0** = None
- **1** = Minimal (may be extreme normal)
- **2** = Mild
- **3** = Moderate
- **4** = Severe

### Items
| Item | Body Region | Description |
|------|-------------|-------------|
| 1 | Muscles of facial expression | Lip smacking, puckering, pouting, blinking |
| 2 | Lips and perioral area | Puckering, pouting, licking lips |
| 3 | Jaw | Biting, clenching, chewing, jaw deviation |
| 4 | Tongue | Lateral, forward, probing movements |
| 5 | Upper extremities | Chorea, athetoid, rhythmic, stereotypic |
| 6 | Lower extremities | Chorea, athetoid, tapping, heel dropping |
| 7 | Neck/shoulders/hips | Rocking, twisting, gyrating, pelvic thrusting |
| 8 | Global severity | Overall severity of dyskinesia (0-4) |
| 9 | Global improvement | Change from prior exam (0-6) |
| 10 | Dental problems | Yes/No for teeth/denture issues |

**Note**: Items 1-4 are facial/oral; items 5-7 are extremities/trunk. The total score sums items 1-7 (range 0-28) or items 1-10 (range 0-40) depending on convention. The commonly used total is items 1-7 (0-28).

### Interpretation
- **Score 0**: No dyskinesia detected
- **Score 1-2 (on ≥2 items) or ≥3 on one item**: Suggestive of mild tardive dyskinesia
- **Score ≥3 on ≥2 items**: Moderate dyskinesia
- **Score ≥4 on any item**: Severe dyskinesia
- **Schooler-Kane criteria for TD**: ≥2 items scored ≥2, or ≥1 item scored ≥3

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
1. Guy W. ECDEU Assessment Manual for Psychopharmacology. NIMH, 1976.
2. Schooler NR, Kane JM. Research diagnoses for tardive dyskinesia. Arch Gen Psychiatry. 1982.
3. AIMS examination procedure: https://www.nimh.nih.gov/