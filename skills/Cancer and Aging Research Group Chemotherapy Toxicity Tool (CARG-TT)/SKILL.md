---
name: Cancer and Aging Research Group Chemotherapy Toxicity Tool (CARG-TT)
description: Estimates the risk of severe chemotherapy-related side effects (Grade 3 or greater toxicity) in older cancer patients aged ≥65 years.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: carg_tt_score
    type: integer
    description: Total CARG-TT score (0-23)
  - name: risk_category
    type: string
    description: Risk category (Low: 0-4, Intermediate: 5-9, High: 10+)
  - name: crcl
    type: float
    description: Estimated creatinine clearance in mL/min using Cockcroft-Gault with adjusted body weight
---

# Cancer and Aging Research Group Chemotherapy Toxicity Tool (CARG-TT)

## Description
The CARG-TT is a validated predictive tool that estimates the risk of severe (Grade 3-5) chemotherapy-related toxicity in older adults (≥65 years) with cancer. It incorporates 11 items spanning patient demographics, cancer/treatment characteristics, laboratory values, and geriatric assessment domains.

## Clinical Use Case
Use this tool before initiating chemotherapy in older adults (≥65 years) to:
- Estimate the likelihood of Grade 3-5 chemotherapy toxicity
- Guide decisions about dose intensity (standard vs. reduced)
- Plan supportive measures and monitoring strategies
- Facilitate shared decision-making about treatment goals

## Calculation Steps

### Step 1: Gather Patient Data
Retrieve the following from the EHR:
- Age, sex, height, weight (from patient_information, vital_signs)
- Cancer type (from admission_record diagnoses)
- Chemotherapy regimen details (from clinical notes)
- Serum creatinine (from laboratory_result)
- Geriatric assessment data: hearing, falls, medication assistance, walking ability, social activity (from examination_report, admission_record)

### Step 2: Calculate Creatinine Clearance (CrCl)
Use Cockcroft-Gault equation with adjusted body weight for obese patients (actual weight >130% of IBW):
- IBW (Devine): Males: 50 + 2.3 × (height_in_inches - 60); Females: 45.5 + 2.3 × (height_in_inches - 60)
- AdjBW = IBW + 0.4 × (actual weight - IBW)
- CrCl (males) = [(140 - age) × weight] / (72 × Scr)
- CrCl (females) = CrCl (males) × 0.85

### Step 3: Assign CARG-TT Points
| Variable | Criteria | Points |
|---|---|---|
| Age | ≥72 years | +2 |
| Cancer type | GI or GU | +2 |
| Chemotherapy dosage | Standard dose | +2 |
| Number of chemo drugs | >1 | +2 |
| CrCl | <34 mL/min | +3 |
| Hearing | Fair/poor/totally deaf | +2 |
| Falls (past 6 months) | ≥1 | +3 |
| Needs help taking medications | Yes | +1 |
| Walking ability | Limited within one block | +2 |
| Social activity | Decreased due to health | +1 |

### Step 4: Sum Points and Classify Risk
- **Low risk**: Score 0-4
- **Intermediate risk**: Score 5-9
- **High risk**: Score 10-23

## Interpretation
- **Low risk (0-4)**: Low likelihood of Grade 3-5 toxicity; standard treatment intensity may be appropriate with routine monitoring.
- **Intermediate risk (5-9)**: Moderate toxicity risk; consider dose adjustments, enhanced supportive measures, and closer monitoring.
- **High risk (10+)**: High likelihood of severe toxicity; strongly consider reduced-intensity regimens, aggressive supportive care, and frequent reassessment. Treatment goals and patient preferences should be explicitly discussed.

## References
- Hurria A, Togawa K, Mohile SG, et al. Predicting chemotherapy toxicity in older adults with cancer: a prospective multicenter study. J Clin Oncol. 2011;29(25):3457-3465.
- MDCalc: https://www.mdcalc.com/calc/10424/cancer-aging-research-group-chemotherapy-toxicity-tool-carg-tt

## How to Run
bash
python "Cancer and Aging Research Group Chemotherapy Toxicity Tool (CARG-TT)/scripts/main.py" --patient_id <PATIENT_ID>

With optional parameters:
- `--chemo_dose`: "Standard dose" (default) or "Reduced dose"
- `--num_drugs`: Number of chemotherapy drugs (default: 2, which means >1)
- `--crcl`: Override creatinine clearance (mL/min) when height/weight unavailable in EHR
- `--hearing`: Override hearing status ("Excellent/good", "Fair", "Poor", "Totally deaf")
- `--falls`: Override number of falls in past 6 months (integer)
- `--meds_help`: Override needs help with medications ("Yes", "No")
- `--walking`: Override walking ability ("Not limited", "Limited")
- `--social_activity`: Override social activity ("Not decreased due to health", "Decreased due to health")

Example:
python "Cancer and Aging Research Group Chemotherapy Toxicity Tool (CARG-TT)/scripts/main.py" --patient_id <PATIENT_ID> --crcl 38 --hearing "Fair" --falls 1
