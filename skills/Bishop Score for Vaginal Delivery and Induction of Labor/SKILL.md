---
name: Bishop Score for Vaginal Delivery and Induction of Labor
description: Assesses cervical readiness for labor induction based on dilation, effacement, station, consistency, and position.
inputs:
  - name: dilation_cm
    type: float
    description: Cervical dilation in centimeters
  - name: effacement_percent
    type: integer
    description: Cervical effacement as a percentage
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
  - name: bishop_score
    type: integer
    description: Total Bishop Score (0-13)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Bishop Score for Vaginal Delivery and Induction of Labor

## Description
The Bishop Score is a scoring system used to assess the readiness of the cervix for labor induction. It evaluates five cervical factors: dilation, effacement, station, consistency, and position. A higher score indicates a more favorable cervix for induction.

## Clinical Use Case
Used when planning induction of labor to determine whether the cervix is favorable for oxytocin induction or if cervical ripening agents should be used first. It is particularly relevant in post-term pregnancies, ruptured membranes without labor, or maternal/fetal indications for delivery.

## Calculation Steps

### Scoring Table

| Factor | Score 0 | Score 1 | Score 2 | Score 3 |
|--------|---------|---------|---------|---------|
| Dilation (cm) | Closed (0) | 1-2 | 3-4 | 5-6 |
| Effacement (%) | 0-30 | 40-50 | 60-70 | ≥80 |
| Station | -3 | -2 | -1/0 | +1/+2 |
| Consistency | Firm | Medium | Soft | — |
| Position | Posterior | Mid | Anterior | — |

1. Assess each of the five cervical factors during a sterile vaginal exam
2. Assign a score (0-3) for each factor based on the table above
3. Sum all five individual scores to get the total Bishop Score (range 0-13)

## Interpretation

- **Score ≤ 6**: Unfavorable cervix — cervical ripening recommended before oxytocin induction
- **Score ≥ 7**: Favorable cervix — induction with oxytocin likely to be successful; cervical ripening may not be necessary
- **Score ≥ 9**: Very favorable — high likelihood of successful vaginal delivery with induction

A nulliparous woman generally needs a higher score for the same probability of successful induction compared to a multiparous woman.

## References
- Bishop EH. Pelvic Scoring for Elective Induction. Obstet Gynecol. 1964;24(2):266-268.
- ACOG Practice Bulletin No. 107: Induction of labor. Obstet Gynecol. 2009;114(2 Pt 1):386-397.

## How to Run

bash
python "Bishop Score for Vaginal Delivery and Induction of Labor/scripts/main.py" --patient_id <PATIENT_ID>


The script retrieves cervical exam findings from the EHR database, calculates the Bishop Score, and provides the total score with clinical interpretation.