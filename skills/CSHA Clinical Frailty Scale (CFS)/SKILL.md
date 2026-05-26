---
name: CSHA Clinical Frailty Scale (CFS)
description: A 9-point clinical frailty scale used to assess baseline frailty in hospitalized elderly patients based on functional status, comorbidity, and activity level.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cfs_score
    type: integer
    description: Clinical Frailty Scale score (1-9)
  - name: cfs_category
    type: string
    description: Descriptive category label for the CFS score
  - name: interpretation
    type: string
    description: Clinical interpretation and recommendations based on the score
---

# CSHA Clinical Frailty Scale (CFS)

## Description
The Clinical Frailty Scale (CFS) is a 9-point ordinal scale developed by the Canadian Study of Health and Aging (CSHA) to quickly assess baseline frailty in older adults. It classifies patients from 1 (Very Fit) to 9 (Terminally Ill) based on their pre-illness functional status, comorbidity burden, and level of dependence on others for activities of daily living.

## Clinical Use Case
The CFS is used at hospital admission to:
- Establish baseline frailty status (pre-illness functional level)
- Predict outcomes including mortality, length of stay, and discharge disposition
- Guide care planning including rehabilitation needs, nutrition risk screening, and pressure injury prevention
- Inform goals-of-care discussions

## Scale Definitions

| Score | Category | Description |
|-------|----------|-------------|
| 1 | Very Fit | Robust, active, energetic, motivated; exercises regularly; among the fittest for their age |
| 2 | Well | Without active disease but less fit than category 1; exercises occasionally |
| 3 | Managing Well | Medical problems well controlled but not regularly active beyond routine walking |
| 4 | Vulnerable | While not dependent on others for daily help, symptoms often limit activities; commonly slowed up or tired |
| 5 | Mildly Frail | Limited dependence on others for instrumental ADLs (e.g., transportation, heavy housework, meal preparation); walks slowly |
| 6 | Moderately Frail | Help needed with both instrumental and basic ADLs (e.g., bathing, dressing); walks slowly with aid |
| 7 | Severely Frail | Completely dependent for all ADLs but not terminally ill; stable but at risk |
| 8 | Very Severely Frail | Completely dependent, approaching end of life; not expected to recover from acute illness |
| 9 | Terminally Ill | Life expectancy less than 6 months, not otherwise frail |

## Calculation Steps

1. **Retrieve patient data**: Query the EHR for admission record (personal history, present illness, past medical history), demographics, diagnostic records, vital signs, examination reports, and laboratory results.
2. **Assess baseline functional status** (pre-illness, NOT acute illness state):
   - Living situation (alone, with family, institution)
   - Mobility aids used (none, cane, walker, rollator, wheelchair, bedbound)
   - Walking endurance (unlimited, limited distance, housebound)
   - ADL independence (bathing, dressing, toileting, transferring, continence, feeding)
   - IADL independence (shopping, cooking, housework, transportation, finances, medications)
   - Exercise habits and activity level
   - Comorbidity burden
   - Weight loss and decreased appetite (nutritional vulnerability indicators)
   - Low serum albumin (<3.5 g/dL) indicating nutritional depletion
   - Elevated CRP indicating systemic inflammation
   - ECOG performance status ≥1 (symptom-limited activity)
   - G8 Geriatric Screening impaired (score ≤14)
3. **Map functional assessment to CFS score**:
   - If lives independently, fully active, exercises regularly → CFS 1-2
   - If medical problems controlled, not regularly active → CFS 3
   - If symptoms limit activities, or vulnerability indicators present (unintentional weight loss + decreased appetite, low albumin, elevated CRP, ECOG ≥1, impaired G8), but no dependence on others → CFS 4
   - If limited dependence on IADLs (transport, housework, meals) → CFS 5
   - If help needed with IADLs AND basic ADLs (bathing, dressing) → CFS 6
   - If completely dependent for all ADLs → CFS 7
   - If completely dependent and approaching end of life → CFS 8
   - If terminally ill with life expectancy <6 months → CFS 9
4. **Generate interpretation and recommendations**

## Interpretation

| Score | Frailty Level | Care Implications |
|-------|--------------|-------------------|
| 1-3 | Fit / Robust | Standard care; low risk of adverse outcomes |
| 4 | Vulnerable | Close monitoring; early mobilization; nutrition and skin risk screening |
| 5 | Mildly Frail | Increased risk of adverse outcomes; prioritize early rehab, nutrition screening, fall prevention |
| 6 | Moderately Frail | High risk of adverse outcomes; aggressive delirium prevention; early PT/OT; mandatory nutrition and skin risk screening; careful medication review |
| 7 | Severely Frail | Very high risk; consider goals-of-care discussion; aggressive supportive care; mandatory comprehensive geriatric assessment |
| 8-9 | Very Severely Frail / Terminally Ill | Focus on comfort and quality of life; palliative approach; goals-of-care discussion essential |

## References
- Rockwood K, et al. A global clinical measure of fitness and frailty in elderly people. CMAJ. 2005;173(5):489-495.
- Rockwood K, Theou O. Using the Clinical Frailty Scale. Geriatric Medicine. 2020.

## How to Run
bash
python "CSHA Clinical Frailty Scale (CFS)/scripts/main.py" --patient_id <PATIENT_ID>
