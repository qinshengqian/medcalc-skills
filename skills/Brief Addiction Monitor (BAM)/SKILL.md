---
name: Brief Addiction Monitor (BAM)
description: A 17-item instrument assessing substance use patterns, risk factors, and protective factors for patients with addiction, developed by the VA for monitoring treatment progress.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: use_score
    type: integer
    description: Substance Use domain score (items 1-3 sum, range 0-90)
  - name: risk_score
    type: integer
    description: Risk Factors domain score (items 4-10 with item 5 reverse-scored, range 0-190)
  - name: protective_score
    type: integer
    description: Protective Factors domain score (items 11-17 sum, range 0-130)
  - name: item_details
    type: object
    description: Individual item scores and clinical source annotations
---

# Brief Addiction Monitor (BAM)

## Description
The Brief Addiction Monitor (BAM) is a 17-item clinical instrument developed by the Department of Veterans Affairs (VA) to assess and monitor substance use, risk factors for relapse, and protective factors supporting recovery. It is designed for repeated administration to track treatment progress over time.

## Clinical Use Case
The BAM is used in addiction medicine and emergency settings to:
- Characterize recent substance use patterns
- Identify risk factors that may complicate withdrawal or increase relapse likelihood
- Assess protective factors that support recovery
- Guide treatment planning and monitoring priorities
- Track progress across treatment episodes

## Calculation Steps

### Domain 1: Substance Use (Items 1-3)
1. **Item 1**: Days used any alcohol in the past 30 days (0-30)
2. **Item 2**: Days used any drugs (illicit or non-prescribed) in the past 30 days (0-30)
3. **Item 3**: Days used more than one substance on the same day in the past 30 days (0-30)

**Use Score = Item 1 + Item 2 + Item 3** (range 0-90)

### Domain 2: Risk Factors (Items 4-10)
4. **Item 4**: Days experienced cravings or urges in the past 30 days (0-30)
5. **Item 5**: Confidence in ability to remain abstinent/sober (0-10) — **reverse scored** for risk (10 - Item 5)
6. **Item 6**: Days experienced emotional or psychological problems (0-30)
7. **Item 7**: Days experienced physical health problems (0-30)
8. **Item 8**: Days troubled by employment or school problems (0-30)
9. **Item 9**: Days troubled by family or social relationship problems (0-30)
10. **Item 10**: Days troubled by legal problems (0-30)

**Risk Score = Item 4 + (10 - Item 5) + Item 6 + Item 7 + Item 8 + Item 9 + Item 10** (range 0-190)

### Domain 3: Protective Factors (Items 11-17)
11. **Item 11**: Days attended self-help group meetings (0-30)
12. **Item 12**: Days engaged in religious or spiritual practices (0-30)
13. **Item 13**: Days engaged in recreational or social activities (0-30)
14. **Item 14**: Days employed or attended school (0-30)
15. **Item 15**: Days had positive family or social interactions (0-30)
16. **Item 16**: Satisfaction with recovery progress (0-10)
17. **Item 17**: Commitment to abstinence/recovery (0-10)

**Protective Score = Item 11 + Item 12 + Item 13 + Item 14 + Item 15 + Item 16 + Item 17** (range 0-130)

## Interpretation

### Substance Use Score (0-90)
- **0-10**: Low use — minimal recent substance involvement
- **11-30**: Moderate use — regular but not daily use pattern
- **31-60**: High use — frequent, multi-substance use
- **61-90**: Very high use — near-daily, multi-substance use

### Risk Factor Score (0-190)
- **0-30**: Low risk — few factors threatening recovery
- **31-70**: Moderate risk — several risk factors present
- **71-120**: High risk — significant barriers to recovery
- **121-190**: Very high risk — pervasive risk factors

### Protective Factor Score (0-130)
- **0-30**: Low protection — minimal recovery supports
- **31-60**: Moderate protection — some supports in place
- **61-90**: Good protection — solid recovery foundation
- **91-130**: Strong protection — robust recovery capital

### Clinical Priority
- **High use + High risk + Low protection**: Urgent need for intensive intervention, close monitoring, and support mobilization
- **Moderate use + Moderate risk**: Structured outpatient treatment with regular monitoring
- **Low use + Low risk + High protection**: Maintenance-focused, relapse prevention

## Data Extraction from EHR
The BAM items are mapped from:
- **admission_record.personal_history**: Alcohol/drug use days, cravings, confidence, social supports, self-help attendance
- **admission_record.past_medical_history**: Prior withdrawal history, complications
- **admission_record.present_illness**: Current withdrawal symptoms, time since last use
- **diagnostic_record**: Active diagnoses (OUD, AUD, anxiety, etc.)
- **vital_signs**: Current physiological status
- **examination_report**: Physical exam findings

Items not directly documented in the EHR are estimated from clinical context with appropriate annotation.

## How to Run
Execute the BAM calculator script with the patient ID:
bash
python "Brief Addiction Monitor (BAM)/scripts/main.py" --patient_id <PATIENT_ID>

Example:
bash
python "Brief Addiction Monitor (BAM)/scripts/main.py" --patient_id P000838_be31d070


The script will:
1. Query the EHR database for admission records and diagnostic data
2. Extract and estimate BAM item values from clinical text
3. Calculate domain scores (Substance Use, Risk Factors, Protective Factors)
4. Provide interpretation and clinical priority assessment
5. Output both formatted text and JSON results

## References
- Cictone, D., et al. (2014). The Brief Addiction Monitor (BAM). VA Office of Mental Health Services.
- Veterans Health Administration. BAM Administration and Scoring Manual.
- Harris, A.H.S., et al. (2014). How do addiction medication services vary by treatment setting? Journal of Substance Abuse Treatment.