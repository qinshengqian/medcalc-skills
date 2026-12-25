---
name: Modified Minnesota Detoxification Scale (mMINDS)
description: Scores objective symptoms for patients with alcohol withdrawal; does not rely on patient self-report, making it suitable for sedated or non-cooperative patients.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: mMINDS_score
    type: integer
    description: Total mMINDS score (range 0-46)
  - name: risk_category
    type: string
    description: Severity category based on total score
---

# Modified Minnesota Detoxification Scale (mMINDS)

## Description
The Modified Minnesota Detoxification Scale (mMINDS) is an objective, observer-rated assessment tool for scoring alcohol withdrawal symptoms. Unlike the CIWA-Ar, the mMINDS does not rely on patient self-report, making it ideal for patients who are sedated, intubated, uncooperative, or otherwise unable to participate in subjective assessments.

## Clinical Use Case
Use the mMINDS when:
- A patient is in alcohol withdrawal and may become sedated from benzodiazepine therapy
- The patient is critically ill, intubated, or has altered mental status
- Ongoing withdrawal monitoring is needed but self-report is unreliable
- An objective, reproducible scoring system is preferred over subjective tools like CIWA-Ar

## Calculation Steps
The mMINDS comprises 9 items, each scored as follows:

1. **Pulse (beats/min)**: <90 = 0; 90-110 = +1; >110 = +2
2. **Diastolic blood pressure (mmHg)**: <90 = 0; 90-110 = +1; >110 = +2
3. **Tremor** (assess with arms extended, fingers spread): Absent = 0; Slightly visible/felt fingertip-to-fingertip = +2; Moderate (noticeably visible with arms extended) = +4; Severe (noticeable even without arm extension) = +6
4. **Sweat**: Absent = 0; Barely/moist palms = +2; Beads visible = +4; Drenching = +6
5. **Hallucinations** (tactile, auditory, visual): Absent = 0; Mild (mostly lucid, sporadic) = +1; Moderate/intermittent = +2; Severe/continuous = +3
6. **Agitation (via RASS)**: RASS ≤0 = 0; RASS +1 = +3; RASS +2 = +6; RASS ≥+3 = +9
7. **Orientation**: Oriented x3 or at baseline or too sedated to assess = 0; Oriented x2 = +2; Oriented x1 = +4; Disoriented = +6
8. **Delusions**: Absent or unable to assess = 0; Present = +6
9. **Seizures**: Not actively seizing = 0; Actively seizing = +6

**Important**: If unable to assess a parameter secondary to oversedation or mechanical ventilation, score = 0 for that parameter.

## Interpretation
- **0-5**: Mild withdrawal
- **6-14**: Moderate withdrawal
- **≥15**: Severe withdrawal

Note: Institutional protocols may vary in their threshold designations. Follow your institution's guidelines for dosing and monitoring intervals.

## How to Run
bash
python Modified\ Minnesota\ Detoxification\ Scale\ mMINDS/scripts/main.py --patient_id <PATIENT_ID>


## References
- DeCarolis DD, et al. Modified Minnesota Detoxification Scale (mMINDS).
- Smith RM, et al. Implementation of the Modified Minnesota Detoxification Scale (mMINDS) for Alcohol Withdrawal Syndrome in Critically Ill Patients. Jt Comm J Qual Patient Saf. 2020.
- Krcmarik KM, et al. Assessment of a Modified MINDS-based Protocol for Alcohol Withdrawal Syndrome. 2023.