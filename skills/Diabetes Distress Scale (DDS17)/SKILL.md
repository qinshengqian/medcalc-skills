---
name: Diabetes Distress Scale (DDS17)
description: Evaluates diabetes-related emotional distress across 4 subscales (emotional burden, physician-related distress, regimen-related distress, diabetes-related interpersonal distress) using a 17-item patient-reported questionnaire.
inputs:
  - name: item_1
    type: integer
    description: "Emotional Burden (EB) - Feeling that diabetes is taking up too much of my mental and physical energy every day (1=Not a problem to 6=A very serious problem)"
  - name: item_2
    type: integer
    description: "Emotional Burden (EB) - Feeling angry, scared, and/or depressed when I think about living with diabetes (1-6)"
  - name: item_3
    type: integer
    description: "Emotional Burden (EB) - Feeling that diabetes controls my life (1-6)"
  - name: item_4
    type: integer
    description: "Emotional Burden (EB) - Feeling that I will end up with serious long-term complications, no matter what I do (1-6)"
  - name: item_5
    type: integer
    description: "Emotional Burden (EB) - Feeling overwhelmed by the demands of living with diabetes (1-6)"
  - name: item_6
    type: integer
    description: "Physician-related Distress (PD) - Feeling that my doctor doesn't know enough about diabetes and diabetes care (1-6)"
  - name: item_7
    type: integer
    description: "Physician-related Distress (PD) - Feeling that my doctor doesn't give me clear enough directions on how to manage my diabetes (1-6)"
  - name: item_8
    type: integer
    description: "Physician-related Distress (PD) - Feeling that my doctor doesn't take my concerns seriously enough (1-6)"
  - name: item_9
    type: integer
    description: "Physician-related Distress (PD) - Feeling that I don't have a doctor who I can see regularly about my diabetes (1-6)"
  - name: item_10
    type: integer
    description: "Regimen-related Distress (RD) - Feeling that I am not testing my blood sugars frequently enough (1-6)"
  - name: item_11
    type: integer
    description: "Regimen-related Distress (RD) - Feeling that I am often failing with my diabetes regimen (1-6)"
  - name: item_12
    type: integer
    description: "Regimen-related Distress (RD) - Not feeling confident in my day-to-day ability to manage diabetes (1-6)"
  - name: item_13
    type: integer
    description: "Regimen-related Distress (RD) - Feeling that I am not sticking closely enough to a good meal plan (1-6)"
  - name: item_14
    type: integer
    description: "Regimen-related Distress (RD) - Not feeling motivated to keep up my diabetes self-management (1-6)"
  - name: item_15
    type: integer
    description: "Interpersonal Distress (ID) - Feeling that friends or family are not supportive enough of my self-care efforts (1-6)"
  - name: item_16
    type: integer
    description: "Interpersonal Distress (ID) - Feeling that friends or family don't appreciate how difficult living with diabetes can be (1-6)"
  - name: item_17
    type: integer
    description: "Interpersonal Distress (ID) - Feeling that friends or family don't give me the emotional support that I would like (1-6)"
outputs:
  - name: dds17_total_mean
    type: float
    description: Mean item score across all 17 items (1.0-6.0)
  - name: eb_subscale_mean
    type: float
    description: Mean item score for Emotional Burden subscale (items 1-5, range 1.0-6.0)
  - name: pd_subscale_mean
    type: float
    description: Mean item score for Physician-related Distress subscale (items 6-9, range 1.0-6.0)
  - name: rd_subscale_mean
    type: float
    description: Mean item score for Regimen-related Distress subscale (items 10-14, range 1.0-6.0)
  - name: id_subscale_mean
    type: float
    description: Mean item score for Interpersonal Distress subscale (items 15-17, range 1.0-6.0)
  - name: distress_level
    type: string
    description: Overall distress classification (Little or none / Moderate / High)
---

# Diabetes Distress Scale (DDS17)

## Description
The Diabetes Distress Scale (DDS17) is a 17-item self-report instrument that evaluates diabetes-related emotional distress in adults with type 1 or type 2 diabetes. It captures four critical dimensions of distress using a 6-point Likert scale (1 = "Not a problem" to 6 = "A very serious problem") concerning the past month.

## Clinical Use Case
Use the DDS17 to:
- Screen for diabetes-related emotional distress at diagnosis and periodically thereafter
- Identify specific sources of distress (emotional burden, physician relationship, regimen demands, interpersonal support)
- Guide conversations about diabetes management challenges
- Monitor changes in distress over time, especially when intensifying therapy
- Determine if distress may be contributing to poor adherence or suboptimal glycemic control

## Calculation Steps
1. **Collect responses**: Ask the patient to rate each of the 17 items on a 1-6 scale based on the past month.
2. **Subscale scoring**: Calculate the mean (average) item score for each subscale:
   - Emotional Burden (EB): Items 1-5 → sum / 5
   - Physician-related Distress (PD): Items 6-9 → sum / 4
   - Regimen-related Distress (RD): Items 10-14 → sum / 5
   - Interpersonal Distress (ID): Items 15-17 → sum / 3
3. **Total score**: Calculate the mean item score across all 17 items → sum of all items / 17
4. **Interpret**: Classify the overall distress level based on the total mean score.

## Interpretation
| Total Mean Score | Distress Level | Clinical Action |
|---|---|---|
| < 2.0 | Little or no distress | No immediate intervention; continue routine monitoring |
| 2.0 - 2.9 | Moderate distress | Address specific distress sources; consider behavioral or educational interventions |
| ≥ 3.0 | High distress | Significant distress warrants targeted intervention; consider referral to mental health professional |

**Important**: Any individual subscale mean ≥ 2.0 warrants attention, even if the total score is < 2.0. A subscale mean ≥ 3.0 indicates high distress in that domain requiring specific intervention.

- High levels of diabetes distress are associated with poor glycemic control, self-care, treatment adherence, and quality of life.
- Consider implementing interventions targeting the sources of distress to improve diabetes management. These may include behavioral modifications, additional efforts to build a therapeutic relationship, disease and treatment education, and ongoing conversations about diabetes distress.

## References
- Polonsky WH, Fisher L, Earles J, et al. Assessing psychosocial distress in diabetes: development of the diabetes distress scale. Diabetes Care. 2005;28(3):626-631.
- Fisher L, Glasgow RE, Mullan JT, et al. Development of a Brief Diabetes Distress Screening Instrument. Ann Fam Med. 2008;6(3):246-252.
- Fisher L, Polonsky WH, Hessler DM, et al. When Is Diabetes Distress Clinically Meaningful? Diabetes Care. 2012;35(2):259-264.

## How to Run
bash
python "Diabetes Distress Scale (DDS17)/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for patient-reported DDS17 item responses
2. If responses are found, calculate the total mean score and all 4 subscale means
3. If responses are not found, report that the DDS17 cannot be calculated due to missing patient-reported data
4. Output a JSON result with all scores and the distress classification