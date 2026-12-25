---
name: Clinical Dementia Rating (CDR) Scale
description: Stages the severity of dementia based on collateral informant data and clinical assessment across six domains: Memory, Orientation, Judgment & Problem Solving, Community Affairs, Home & Hobbies, and Personal Care.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: memory_score
    type: float
    description: CDR box score for Memory domain (0, 0.5, 1, 2, 3)
  - name: orientation_score
    type: float
    description: CDR box score for Orientation domain (0, 0.5, 1, 2, 3)
  - name: judgment_score
    type: float
    description: CDR box score for Judgment & Problem Solving domain (0, 0.5, 1, 2, 3)
  - name: community_affairs_score
    type: float
    description: CDR box score for Community Affairs domain (0, 0.5, 1, 2, 3)
  - name: home_hobbies_score
    type: float
    description: CDR box score for Home & Hobbies domain (0, 0.5, 1, 2, 3)
  - name: personal_care_score
    type: float
    description: CDR box score for Personal Care domain (0, 0.5, 1, 2, 3)
  - name: global_cdr
    type: float
    description: Global CDR score summarizing overall dementia severity (0, 0.5, 1, 2, 3)
  - name: cdr_stage
    type: string
    description: Descriptive label for the CDR stage
---

# Clinical Dementia Rating (CDR) Scale

## Description
The CDR is a standardized staging instrument for rating the severity of dementia. It uses a semi-structured interview with both the patient and an informant to assess cognitive and functional performance across six domains. A global CDR score is derived using a structured algorithm from the individual box scores.

## Clinical Use Case
Used when collateral information (e.g., from family/caregivers) suggests pre-existing cognitive decline, and the clinician needs to systematically stage the severity of underlying dementia. Essential for distinguishing delirium alone from delirium superimposed on dementia, guiding prognosis, discharge planning, and long-term care discussions.

## Calculation Steps

### Step 1: Assess Each Domain
Score each domain on the CDR scale: 0 (none), 0.5 (questionable/mild), 1 (mild), 2 (moderate), 3 (severe).

- **Memory**: Forgetfulness, partial recollection, consistent forgetfulness, only retains learned material, or no memory.
- **Orientation**: Full orientation to some difficulty with time, to impaired time/person, to only oriented to person, or no orientation.
- **Judgment & Problem Solving**: Solves everyday problems well to slight impairment to moderate difficulty to severely impaired to no judgment.
- **Community Affairs**: Independent to slight impairment to unable to function independently to only engaged at home to no outside activities.
- **Home & Hobbies**: Life at home/hobbies preserved to slightly impaired to mildly impaired to only simple chores to no function.
- **Personal Care**: Fully capable to needs occasional prompting to needs assistance with dressing/hygiene to requires much help to requires total care.

### Step 2: Determine Global CDR
Memory is the primary domain. Apply the CDR Scoring Algorithm:
1. If at least 3 secondary domains score the same as Memory → Global CDR = Memory score
2. If at least 3 secondary domains score 1+ levels above Memory → Global CDR = Memory score + 1
3. Otherwise → Global CDR = Memory score

Special rules apply for Memory = 0: Global CDR = 0 if all secondary ≤ 0, else 0.5 if any secondary = 0.5.

### Step 3: Interpret Global CDR
- 0 = No dementia
- 0.5 = Questionable / Very mild dementia (MCI)
- 1 = Mild dementia
- 2 = Moderate dementia
- 3 = Severe dementia

## Interpretation
- **CDR 0**: No cognitive impairment; delirium is likely the sole diagnosis.
- **CDR 0.5**: Very mild / questionable dementia; delirium superimposed on MCI; prognosis for full cognitive recovery is guarded; close post-discharge follow-up needed.
- **CDR 1**: Mild dementia; delirium superimposed on mild dementia; expect partial recovery; plan for supervised living or increased home support.
- **CDR 2**: Moderate dementia; delirium superimposed on moderate dementia; expect limited recovery; plan for significant caregiving support.
- **CDR 3**: Severe dementia; delirium superimposed on severe dementia; focus on comfort and behavioral management.

## References
- Morris JC. The Clinical Dementia Rating (CDR): current version and scoring rules. Neurology. 1993;43(11):2412-2414.
- Morris JC. Clinical Dementia Rating: a reliable and valid diagnostic and staging measure for dementia of the Alzheimer type. Int Psychogeriatr. 1997;9 Suppl 1:173-176.

## How to Run
bash
python "Clinical Dementia Rating Scale/scripts/main.py" --patient_id <PATIENT_ID>
