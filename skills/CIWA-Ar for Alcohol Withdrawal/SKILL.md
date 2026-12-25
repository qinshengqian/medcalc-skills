---
name: CIWA-Ar for Alcohol Withdrawal
description: Clinical Institute Withdrawal Assessment for Alcohol, Revised - a validated 10-item scale to quantify the severity of alcohol withdrawal symptoms and guide treatment decisions.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
  - name: nausea_vomiting
    type: integer
    description: CIWA-Ar nausea and vomiting score (0-7)
  - name: tremor
    type: integer
    description: CIWA-Ar tremor score (0-7)
  - name: paroxysmal_sweats
    type: integer
    description: CIWA-Ar paroxysmal sweats score (0-7)
  - name: anxiety
    type: integer
    description: CIWA-Ar anxiety score (0-7)
  - name: agitation
    type: integer
    description: CIWA-Ar agitation score (0-7)
  - name: tactile_disturbances
    type: integer
    description: CIWA-Ar tactile disturbances score (0-7)
  - name: auditory_disturbances
    type: integer
    description: CIWA-Ar auditory disturbances score (0-7)
  - name: visual_disturbances
    type: integer
    description: CIWA-Ar visual disturbances score (0-7)
  - name: headache_fullness
    type: integer
    description: CIWA-Ar headache and fullness in head score (0-7)
  - name: orientation_clouding
    type: integer
    description: CIWA-Ar orientation and clouding of sensorium score (0-4)
outputs:
  - name: total_ciwa_ar
    type: integer
    description: Total CIWA-Ar score (0-67)
  - name: severity
    type: string
    description: Withdrawal severity category (mild/moderate/severe/very severe)
---

# CIWA-Ar for Alcohol Withdrawal

## Description
The Clinical Institute Withdrawal Assessment for Alcohol, Revised (CIWA-Ar) is a validated, clinician-administered 10-item rating scale that quantifies the severity of alcohol withdrawal syndrome. It is the gold standard for monitoring alcohol withdrawal and guiding symptom-triggered treatment with benzodiazepines.

## Clinical Use Case
Used to systematically assess and monitor the severity of alcohol withdrawal in patients presenting with symptoms. Guides treatment decisions including:
- Need for pharmacotherapy
- Type and dose of benzodiazepine
- Level of monitoring required
- Frequency of reassessment

## Calculation Steps
The CIWA-Ar consists of 10 items, each scored by clinical observation and patient interview:

1. **Nausea and Vomiting** (0-7): 0=none, 4=moderate with dry heaves, 7=severe constant
2. **Tremor** (0-7): 0=none, 4=moderate with arms extended, 7=severe even without extension
3. **Paroxysmal Sweats** (0-7): 0=none, 4=beads of sweat on forehead, 7=drenching sweats
4. **Anxiety** (0-7): 0=at ease, 4=moderately anxious/guarded, 7=acute panic
5. **Agitation** (0-7): 0=normal, 4=moderately fidgety/restless, 7=constant thrashing/pacing
6. **Tactile Disturbances** (0-7): 0=none, 4=moderate hallucinations, 7=continuous hallucinations
7. **Auditory Disturbances** (0-7): 0=none, 4=moderate hallucinations, 7=continuous hallucinations
8. **Visual Disturbances** (0-7): 0=none, 4=moderate hallucinations, 7=continuous hallucinations
9. **Headache, Fullness in Head** (0-7): 0=none, 4=moderate, 7=extremely severe
10. **Orientation and Clouding of Sensorium** (0-4): 0=oriented, 4=disoriented

**Total Score** = Sum of all 10 items (range 0-67)

## Interpretation
| Score Range | Severity | Recommended Action |
|-------------|----------|-------------------|
| 0-8 | Mild withdrawal | Reassess q4h; may not require pharmacotherapy |
| 9-15 | Moderate withdrawal | Consider benzodiazepine therapy; reassess q2-4h |
| 16-20 | Severe withdrawal | Benzodiazepine therapy indicated; close monitoring q1-2h |
| >20 | Very severe withdrawal | ICU-level care; aggressive treatment; reassess q1h |

## How to Run
bash
python CIWA-Ar\ for\ Alcohol\ Withdrawal/scripts/main.py --patient_id <PATIENT_ID>


The script will query the EHR for vital signs data and prompt for clinical assessment scores for each CIWA-Ar item based on the patient's presentation.

## References
- Sullivan JT, Sykora K, Schneiderman J, et al. Assessment of alcohol withdrawal: the revised clinical institute withdrawal assessment for alcohol scale (CIWA-Ar). Br J Addict. 1989;84(11):1353-1357.
- Mayo-Smith MF. Pharmacological management of alcohol withdrawal. A meta-analysis and evidence-based practice guideline. JAMA. 1997;278(2):144-151.