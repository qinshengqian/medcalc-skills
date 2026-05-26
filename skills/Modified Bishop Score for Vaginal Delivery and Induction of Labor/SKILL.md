---
name: Modified Bishop Score for Vaginal Delivery and Induction of Labor
description: Assesses cervical readiness for labor induction using cervical length (cm) instead of effacement (%), along with dilation, station, consistency, and position.
inputs:
  - name: dilation_cm
    type: float
    description: Cervical dilation in centimeters
  - name: cervical_length_cm
    type: float
    description: Cervical length in centimeters (replaces effacement in the modified score)
  - name: station
    type: integer
    description: Fetal station (-3 to +2 scale)
  - name: consistency
    type: string
    description: Cervical consistency (firm, medium, soft)
  - name: position
    type: string
    description: Cervical position (posterior, mid, anterior)
outputs:
  - name: modified_bishop_score
    type: integer
    description: Total Modified Bishop Score (0-13)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Modified Bishop Score for Vaginal Delivery and Induction of Labor

## Description
The Modified Bishop Score is a scoring system used to assess the readiness of the cervix for labor induction. It is a modification of the original Bishop Score that replaces effacement (%) with cervical length (cm), which can be more accurately measured via ultrasound or digital exam. It evaluates five cervical factors: dilation, cervical length, station, consistency, and position. A higher score indicates a more favorable cervix for induction.

## Clinical Use Case
Used when planning induction of labor to determine whether the cervix is favorable for oxytocin induction or if cervical ripening agents should be used first. The modified version is particularly useful when cervical length is measured via ultrasound rather than estimating effacement. It is relevant in post-term pregnancies, ruptured membranes without labor, TOLAC/VBAC candidates, or maternal/fetal indications for delivery.

## Calculation Steps

### Scoring Table

| Factor | Score 0 | Score 1 | Score 2 | Score 3 |
|--------|---------|---------|---------|---------|
| Dilation (cm) | Closed (0) | 1-2 | 3-4 | ≥5 |
| Cervical Length (cm) | ≥4 | 3 | 2 | ≤1 |
| Station | -3 | -2 | -1/0 | +1/+2 |
| Consistency | Firm | Medium | Soft | — |
| Position | Posterior | Mid | Anterior | — |

1. Assess each of the five cervical factors during a sterile vaginal exam and/or ultrasound
2. Assign a score (0-3) for each factor based on the table above
3. Sum all five individual scores to get the total Modified Bishop Score (range 0-13)

### Key Difference from Original Bishop Score
The original Bishop Score uses effacement (%): 0-30 → 0, 40-50 → 1, 60-70 → 2, ≥80 → 3.
The Modified Bishop Score replaces this with cervical length (cm): ≥4 → 0, 3 → 1, 2 → 2, ≤1 → 3.
Shorter cervical length (more effaced) receives a higher score, consistent with greater cervical favorability.

## Interpretation

- **Score ≤ 4**: Unfavorable cervix — cervical ripening is recommended before oxytocin induction
- **Score 5-6**: Equivocal/moderately favorable — cervical ripening may still be beneficial
- **Score 7-8**: Favorable cervix — induction with oxytocin is likely to be successful; cervical ripening may not be necessary
- **Score ≥ 9**: Very favorable — high likelihood of successful vaginal delivery with induction

A nulliparous woman generally needs a higher score for the same probability of successful induction compared to a multiparous woman.

## References
- Bishop EH. Pelvic Scoring for Elective Induction. Obstet Gynecol. 1964;24(2):266-268.
- Crane JM, Delaney T, Butt KD, et al. Determinants of successful prostaglandin cervical ripening and induction of labor. Am J Obstet Gynecol. 2002;186(5):939-944.
- ACOG Practice Bulletin No. 107: Induction of labor. Obstet Gynecol. 2009;114(2 Pt 1):386-397.

## How to Run

bash
python "Modified Bishop Score for Vaginal Delivery and Induction of Labor/scripts/main.py" --patient_id <PATIENT_ID>


The script retrieves cervical exam findings from the EHR database, calculates the Modified Bishop Score, and provides the total score with clinical interpretation.