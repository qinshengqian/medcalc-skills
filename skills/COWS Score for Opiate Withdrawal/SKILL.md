---
name: COWS Score for Opiate Withdrawal
description: Quantifies severity of opiate withdrawal using the Clinical Opiate Withdrawal Scale (COWS), an 11-item validated instrument.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database
outputs:
  - name: cows_score
    type: integer
    description: Total COWS score (0-48+)
  - name: severity
    type: string
    description: Withdrawal severity category (mild/moderate/moderately severe/severe)
  - name: item_scores
    type: object
    description: Individual scores for each of the 11 COWS items
---

# COWS Score for Opiate Withdrawal

## Description
The Clinical Opiate Withdrawal Scale (COWS) is a validated, 11-item clinician-administered instrument that quantifies the severity of opiate withdrawal. It is widely used in clinical settings to objectively assess withdrawal symptoms, guide buprenorphine induction timing, and monitor treatment response.

## Clinical Use Case
- Assessing severity of opioid withdrawal in patients who have discontinued or reduced opioid use
- Determining readiness for buprenorphine induction (COWS >5-6 minimum; >10 preferred)
- Monitoring withdrawal during naloxone reversal or detoxification
- Avoiding precipitated withdrawal when initiating partial agonist therapy

## Calculation Steps
The COWS score is calculated by summing scores across 11 clinical items:

1. **Resting Pulse Rate** (0-4): ≤80=0, 81-100=1, 101-120=2, >120=4
2. **Sweating** (0-4): None=0, Chills/flushing=1, Flushed/moist face=2, Beads of sweat=3, Streaming sweat=4
3. **Restlessness** (0-5): Still=0, Reports difficulty=1, Frequent shifting=3, Unable to sit still=5
4. **Pupil Size** (0-5): Normal=0, Possibly larger=1, Moderately dilated=2, Only iris rim visible=5
5. **Bone/Joint Aches** (0-4): None=0, Mild diffuse=1, Severe diffuse=2, Rubbing/unable to sit still=4
6. **Runny Nose/Tearing** (0-4): None=0, Stuffiness/moist eyes=1, Running nose/tearing=2, Constant=4
7. **GI Upset** (0-5): None=0, Cramps=1, Nausea or loose stool=2, Vomiting or diarrhea=3, Multiple episodes=5
8. **Tremor** (0-4): None=0, Felt not observed=1, Slight observable=2, Gross tremor/twitching=4
9. **Yawning** (0-4): None=0, 1-2 times=1, 3+ times=2, Several per minute=4
10. **Anxiety/Irritability** (0-4): None=0, Reports increasing=1, Obviously irritable=2, Cannot participate=4
11. **Gooseflesh** (0-5): Smooth=0, Piloerection felt=3, Prominent piloerection=5

## Interpretation
| Score Range | Severity |
|-------------|----------|
| 0-4         | No active withdrawal |
| 5-12        | Mild withdrawal |
| 13-24       | Moderate withdrawal |
| 25-36       | Moderately severe withdrawal |
| >36         | Severe withdrawal |

**Buprenorphine Induction**: Score >5-6 minimum; >10 preferred to avoid precipitated withdrawal.

## How to Run
bash
python "COWS Score for Opiate Withdrawal/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Wesson DR, Ling W. The Clinical Opiate Withdrawal Scale (COWS). J Psychoactive Drugs. 2003;35(2):253-259.
- NIDA Clinical Opiate Withdrawal Scale: https://nida.nih.gov/sites/default/files/ClinicalOpiateWithdrawalScale.pdf
- MD Calc COWS: https://www.mdcalc.com/calc/1985/cows-score-opiate-withdrawal