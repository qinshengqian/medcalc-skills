---
name: Dehydration: Assessing Kids Accurately (DHAKA) Score
description: Classifies dehydration severity in children <5 years with acute diarrhea using clinical signs (general appearance, respirations, skin pinch, tears).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for clinical data.
outputs:
  - name: dhaka_score
    type: integer
    description: The total DHAKA Score (0-12 range possible).
  - name: dehydration_category
    type: string
    description: Classification of dehydration severity (No dehydration, Some dehydration, Severe dehydration).
---

# Dehydration: Assessing Kids Accurately (DHAKA) Score

## Description
The DHAKA (Dehydration: Assessing Kids Accurately) Score is a validated clinical prediction tool that classifies the severity of dehydration in children under 5 years of age presenting with acute diarrhea. It was derived and validated in resource-limited settings and outperforms the WHO algorithm for dehydration assessment.

## Clinical Use Case
This score is used when evaluating a child <5 years old who presents with acute diarrhea and suspected dehydration. It helps clinicians determine whether the child can be managed with oral rehydration therapy (ORT) or requires immediate IV fluid resuscitation. The DHAKA Score should not replace clinical judgment — flags such as shock or altered mental status should prompt urgent intervention regardless of the score.

## Calculation Steps
The DHAKA Score is calculated by summing points from four clinical parameters:

### 1. General Appearance
| Finding | Points |
|---|---|
| Normal | 0 |
| Restless/Irritable | +2 |
| Lethargic/Unconscious | +4 |

### 2. Respirations
| Finding | Points |
|---|---|
| Normal | 0 |
| Deep | +2 |

### 3. Skin Pinch
| Finding | Points |
|---|---|
| Normal | 0 |
| Slow | +2 |
| Very slow | +4 |

### 4. Tears
| Finding | Points |
|---|---|
| Normal | 0 |
| Decreased | +1 |
| Absent | +2 |

### Total Score = Sum of all parameter points

## Interpretation
| Score Range | Dehydration Category | Management |
|---|---|---|
| 0–1 | No dehydration | Encourage fluid intake, continue normal diet, educate on warning signs |
| 2–3 | Some dehydration | Supervised oral rehydration therapy (ORT), consider short-term observation |
| ≥4 | Severe dehydration | Initiate IV rehydration immediately, hospitalize if resources allow, monitor for complications |

## Data Source
Clinical parameters are extracted from:
- **General Appearance**: `admission_record.physical_examination` — look for keywords like 'restless', 'irritable', 'lethargic', 'unconscious'
- **Respirations**: `vital_signs.breathe` and `admission_record.physical_examination` — look for 'deep' breathing pattern
- **Skin Pinch**: `admission_record.physical_examination` — look for 'slow' or 'very slow' skin pinch
- **Tears**: `admission_record.physical_examination` — look for 'no tears', 'absent tears', 'decreased tears'

## How to Run
bash
python "Dehydration Assessing Kids Accurately DHAKA Score/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Dehydration Assessing Kids Accurately DHAKA Score/scripts/main.py" --patient_id P000868_4fbe049b


## References
- Levine AC, et al. Derivation and Internal Validation of the DHAKA Score. Ann Emerg Med. 2015.
- Levine AC, et al. External validation of the DHAKA score and comparison with the current IMCI algorithm. Lancet Glob Health. 2016.
- MDCalc: https://www.mdcalc.com/calc/10592/dehydration-assessing-kids-accurately-dhaka-score