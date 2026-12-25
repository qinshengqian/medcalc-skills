---
name: Emory Model (TIPSS)
description: Predicts the probability of successful vaginal delivery following induction of labor based on key obstetric factors.
inputs:
  - name: gestational_age_weeks
    type: integer
    description: Gestational age in completed weeks
  - name: parity
    type: integer
    description: Parity (0 = nulliparous, 1 = multiparous)
  - name: cervical_dilation_cm
    type: integer
    description: Cervical dilation in centimeters
  - name: effacement_percent
    type: integer
    description: Cervical effacement as a percentage (0-100)
  - name: station
    type: integer
    description: Fetal station (-3 to +3 scale)
  - name: cervical_consistency
    type: string
    description: Cervical consistency (soft, medium, firm)
outputs:
  - name: tipss_score
    type: integer
    description: Total TIPSS score (0-6)
  - name: probability_vaginal_delivery
    type: integer
    description: Estimated probability of successful vaginal delivery (%)
---

# Emory Model (TIPSS)

## Description
The Emory Model (TIPSS - Trial of Induction Prediction Score System) is a validated clinical scoring tool used to predict the likelihood of successful vaginal delivery following induction of labor. It integrates key obstetric factors including gestational age, parity, and cervical assessment findings to generate a score that correlates with the probability of vaginal delivery.

## Clinical Use Case
This calculator is used when a decision has been made to induce labor and the clinician needs to:
- Estimate the probability of successful vaginal delivery
- Counsel patients about realistic expectations for their induction
- Identify patients who may be at higher risk for cesarean delivery
- Guide discussions about contingency planning

## Calculation Steps
The TIPSS score is calculated by assigning 1 point for each of the following favorable factors:

1. **Gestational age ≥40 weeks**: 1 point (term or post-term pregnancies have higher success rates)
2. **Multiparous (parity ≥1)**: 1 point (prior vaginal delivery significantly increases success)
3. **Cervical dilation ≥2 cm**: 1 point (more dilated cervix is more favorable)
4. **Effacement ≥60%**: 1 point (greater effacement indicates a more favorable cervix)
5. **Station ≥-2**: 1 point (lower station indicates engagement and more favorable conditions)
6. **Cervical consistency soft**: 1 point (soft cervix responds better to induction)

Total score ranges from 0 to 6 points.

### Probability Mapping
| TIPSS Score | Estimated Probability of Vaginal Delivery |
|-------------|------------------------------------------|
| 0-2         | <40%                                     |
| 3           | ~50%                                     |
| 4           | ~65%                                     |
| 5-6         | ~80%                                     |

## Interpretation
- **Score 5-6 (High probability, ~80%)**: Very favorable for vaginal delivery. Patient can be counseled optimistically.
- **Score 4 (Moderate probability, ~65%)**: Reasonably favorable. Vaginal delivery is likely but not guaranteed.
- **Score 3 (Intermediate probability, ~50%)**: Uncertain outcome. Should counsel about both possibilities and prepare for potential cesarean.
- **Score 0-2 (Low probability, <40%)**: Unfavorable for vaginal delivery. Consider cervical ripening or discuss possibility of cesarean delivery.

## References
- Kerns J, et al. Trial of Induction Prediction Score System (TIPSS) for predicting vaginal delivery after induction of labor.
-ACOG Practice Bulletin No. 107: Induction of labor. Obstet Gynecol. 2009;114(2 Pt 1):386-397.

## How to Run
bash
python "Emory Model TIPSS/scripts/main.py" --patient_id <PATIENT_ID>
