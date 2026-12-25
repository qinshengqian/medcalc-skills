---
name: International Index of Erectile Function (IIEF-5)
description: A 5-item validated questionnaire to assess erectile dysfunction severity based on patient-reported sexual function over the past 6 months.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: iief5_score
    type: integer
    description: Total IIEF-5 score (range 5-25)
  - name: severity
    type: string
    description: Erectile dysfunction severity category
---

# International Index of Erectile Function (IIEF-5)

## Description
The IIEF-5 is a brief, validated, self-administered questionnaire that assesses erectile function over the past 6 months. It consists of 5 items, each scored on a 5-point scale (1-5), yielding a total score range of 5-25. Lower scores indicate more severe erectile dysfunction.

## Clinical Use Case
The IIEF-5 is used to screen for and classify the severity of erectile dysfunction (ED) in clinical settings. It helps clinicians determine whether lifestyle changes and first-line therapy (e.g., PDE5 inhibitors) are sufficient, or whether further workup for underlying causes or urology referral is needed.

## Calculation Steps

### Step 1: Retrieve Patient-Reported Sexual Function Data
Query the `examination_report` table for the patient's sexual function assessment (exam_type = 'Patient-reported assessment', exam_item_name containing 'Sexual function assessment').

### Step 2: Score Each of the 5 IIEF-5 Items

**Q1: Confidence in getting and keeping an erection**
- 1 = Very low
- 2 = Low
- 3 = Moderate
- 4 = High
- 5 = Very high

**Q2: Frequency of erections hard enough for penetration**
- 1 = Almost never/never
- 2 = A few times (much less than half the time)
- 3 = Sometimes (about half the time)
- 4 = Most times (much more than half the time)
- 5 = Almost always/always

**Q3: Frequency of maintaining erection after penetration**
- 1 = Almost never/never
- 2 = A few times (much less than half the time)
- 3 = Sometimes (about half the time)
- 4 = Most times (much more than half the time)
- 5 = Almost always/always

**Q4: Difficulty maintaining erection to completion of intercourse**
- 1 = Extremely difficult
- 2 = Very difficult
- 3 = Difficult
- 4 = Slightly difficult
- 5 = Not difficult

**Q5: Frequency of satisfactory intercourse**
- 1 = Almost never/never
- 2 = A few times (much less than half the time)
- 3 = Sometimes (about half the time)
- 4 = Most times (much more than half the time)
- 5 = Almost always/always

### Step 3: Sum the Scores
Total IIEF-5 Score = Q1 + Q2 + Q3 + Q4 + Q5 (range: 5-25)

### Step 4: Classify Severity
- 5-7: Severe ED
- 8-11: Moderate ED
- 12-16: Mild-moderate ED
- 17-21: Mild ED
- 22-25: No ED

## Interpretation
- **Severe ED (5-7):** Significant impairment; consider comprehensive workup for organic causes (vascular, hormonal, neurological), urology referral, and discussion of second-line or third-line therapies (injections, vacuum devices, penile implants).
- **Moderate ED (8-11):** Notable dysfunction; first-line PDE5 inhibitors appropriate alongside lifestyle modification; consider basic lab workup (lipids, glucose, testosterone) if not recently done.
- **Mild-moderate ED (12-16):** Some difficulty; trial of PDE5 inhibitors and lifestyle changes; monitor response.
- **Mild ED (17-21):** Minimal dysfunction; often managed with lifestyle changes and as-needed medication.
- **No ED (22-25):** Normal erectile function; no treatment needed.

## References
1. Rosen RC, Cappelleri JC, Smith MD, et al. Development and evaluation of an abridged, 5-item version of the International Index of Erectile Function (IIEF-5) as a diagnostic tool for erectile dysfunction. Int J Impot Res. 1999;11(6):319-326.
2. Cappelleri JC, Rosen RC. The Sexual Health Inventory for Men (SHIM): a 5-year review of research and clinical experience. Int J Impot Res. 2005;17(4):307-319.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's sexual function assessment
2. Extract and score each of the 5 IIEF-5 items
3. Calculate the total score and classify severity
4. Output the results as JSON