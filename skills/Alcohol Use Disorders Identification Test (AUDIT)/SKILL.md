---
name: Alcohol Use Disorders Identification Test (AUDIT)
description: Screen for active alcohol abuse or dependence using the WHO-validated 10-item questionnaire, mapping EHR clinical documentation to AUDIT item scores
inputs:
  - name: patient_id
    type: string
    description: Patient ID in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total AUDIT score (0-40), estimated from clinical documentation
  - name: audit_c_score
    type: integer
    description: AUDIT-C subscore (items 1-3 only, 0-12)
  - name: risk_zone
    type: string
    description: "Risk zone: Zone I (0-7), Zone II (8-15), Zone III (16-19), Zone IV (20+)"
  - name: risk_category
    type: string
    description: "Risk category: Low risk, Hazardous drinking, Harmful drinking, Likely alcohol dependence"
  - name: recommended_action
    type: string
    description: Clinical recommendation based on risk category
---

# Alcohol Use Disorders Identification Test (AUDIT)

## Description
The Alcohol Use Disorders Identification Test (AUDIT) is a 10-item screening tool developed by the World Health Organization (WHO) to identify hazardous and harmful alcohol consumption, as well as alcohol use disorders (alcohol dependence). This skill maps clinical documentation from the EHR `admission_record.personal_history` field to AUDIT item scores.

## Clinical Use Case
- Screening for alcohol use disorders in inpatient settings
- Assessing withdrawal risk and need for prophylactic treatment in hospitalized patients
- Documenting alcohol use severity for liver transplant evaluation
- Guiding referral to addiction medicine or counseling services

## Calculation Steps
1. Query `admission_record.personal_history` for alcohol use documentation
2. Query `diagnostic_record` for alcohol-related diagnoses
3. Split personal_history by semicolons into segments for targeted matching
4. Map each AUDIT item using regex-based pattern matching:
   - **Q1 (Frequency):** Matches patterns like "≥4 days/week", "daily", "heavy alcohol use"
   - **Q2 (Quantity):** Extracts numeric drinks/day (e.g., "≥10 drinks/day" → score 4)
   - **Q3 (Binge):** Inferred from 6+ drink mentions, or from 10+ drinks/day pattern
   - **Q4 (Unable to stop):** Matches "inability to stop", "unable to stop"
   - **Q5 (Failed obligations):** Matches "missed obligation", "failed attempts"
   - **Q6 (Morning drink):** Matches "morning drinking", "eye-opener"
   - **Q7 (Guilt/remorse):** Matches "guilt", "remorse"
   - **Q8 (Blackouts):** Matches "blackout", "unable to remember"
   - **Q9 (Injury):** Matches "injury" + timing (past year → 4, unclear → 2)
   - **Q10 (Others concerned):** Matches "advised reduction", "concern", "cut down/back"
5. Sum all item scores for total AUDIT score (0-40)
6. Compute AUDIT-C (items 1-3) subscore (0-12)
7. Classify risk zone based on total score

### Scoring Key
**Items 1-8 (frequency-based):** 0=Never, 1=Less than monthly, 2=Monthly, 3=Weekly, 4=Daily/almost daily
**Items 9-10 (harm-based):** 0=No, 2=Yes but not in past year, 4=Yes in past year

## Interpretation
| Score Range | Risk Zone | Category | Recommended Action |
|-------------|-----------|----------|-------------------|
| 0-7 | Zone I | Low risk | Alcohol education |
| 8-15 | Zone II | Hazardous drinking | Simple advice, brief intervention |
| 16-19 | Zone III | Harmful drinking | Brief counseling, continued monitoring |
| 20-40 | Zone IV | Likely alcohol dependence | Further diagnostic evaluation, referral to specialist |

**AUDIT-C (items 1-3):** Score ≥4 (men) or ≥3 (women) suggests hazardous drinking.

## Important Notes
- The AUDIT is a **self-report questionnaire**; EHR-based estimates are approximations
- Items without documented evidence are scored as 0 (conservative default)
- A formal AUDIT should be administered for complete, validated scoring
- A standard drink ≈ 10-14g ethanol

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Saunders JB, Aasland OG, Babor TF, et al. Development of the Alcohol Use Disorders Identification Test (AUDIT): WHO Collaborative Project on Early Detection of Persons with Harmful Alcohol Consumption--II. Addiction. 1993;88(6):791-804.
- Babor TF, Higgins-Biddle JC, Saunders JB, Monteiro M. AUDIT: The Alcohol Use Disorders Identification Test: Guidelines for Use in Primary Care. Geneva: WHO, 2001 (2nd ed.).