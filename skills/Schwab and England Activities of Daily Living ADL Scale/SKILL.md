---
name: Schwab and England Activities of Daily Living (ADL) Scale
description: Rates the level of independence in activities of daily living for Parkinson's disease patients on a percentage scale from 0% to 100%.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: score_percent
    type: integer
    description: The Schwab and England ADL score as a percentage (0-100 in 10% increments)
  - name: score_description
    type: string
    description: The descriptive label corresponding to the score
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Schwab and England Activities of Daily Living (ADL) Scale

## Description
The Schwab and England ADL Scale is a clinician-rated or patient-rated scale that estimates the percentage of independence in daily activities for patients with Parkinson's disease. It ranges from 0% (vegetative/bedridden) to 100% (completely independent). It is widely used alongside the Hoehn and Yahr Scale to provide a functional assessment complementing the motor staging.

## Clinical Use Case
This scale is used to:
- Quantify the functional impact of Parkinson's disease motor symptoms on daily living
- Track disease progression and functional decline over time
- Guide discussions about therapy, rehabilitation, and support services
- Complement the Hoehn and Yahr staging with a functional independence measure

## Calculation Steps
1. Query the patient's diagnostic records to confirm Parkinson's disease diagnosis
2. Retrieve examination reports to extract clinical findings related to ADL function
3. Assess the following clinical indicators from the examination data:
   - Overall level of independence in daily activities
   - Speed and efficiency of task completion (e.g., time multiplier for chores)
   - Difficulty with specific chores or self-care activities
   - Need for assistance or dependency on others
4. Map the clinical findings to the Schwab and England percentage scale:
   - **100%**: Completely independent. Able to do all chores without slowness, difficulty, or impairment.
   - **90%**: Completely independent. Able to do all chores with some slowness, difficulty, or impairment, but no assistance needed.
   - **80%**: Independent in most chores. Takes twice as long to complete chores. Conscious of difficulty and slowness.
   - **70%**: Not completely independent. More difficulty with some chores. Takes three to four times as long for some chores. Must spend a large part of the day on chores.
   - **60%**: Some dependency. Can do most chores, but exceedingly slowly and with much effort and some errors; only occasionally independent.
   - **50%**: More dependent. Help with half of chores; slower; etc.
   - **40%**: Very dependent. Can assist with all chores but rarely does any alone.
   - **30%**: With effort, now and then does a few chores alone or begins alone, but quite dependent.
   - **20%**: Nothing alone. Can do some slight help with some chores; quite dependent.
   - **10%**: Totally dependent, helpless.
   - **0%**: Vegetative functions such as swallowing, bladder, and bowel are not functioning; bedridden.
5. Return the score with descriptive label and clinical interpretation.

## Interpretation
| Score Range | Functional Level |
|-------------|-----------------|
| 90-100% | High independence with minimal or no functional limitation |
| 70-80% | Moderate independence with noticeable slowing and difficulty |
| 50-60% | Partial dependency requiring assistance with many activities |
| 30-40% | Significant dependency, can assist but rarely independent |
| 0-20% | Severe dependency to completely helpless/bedridden |

## References
- Schwab RS, England AC. Projection technique for evaluating surgery in Parkinson's disease. In: Gillingham FJ, Donaldson ML, eds. Third Symposium on Parkinson's Disease. Edinburgh: E&S Livingstone; 1969:152-157.
- Goetz CG, et al. Movement Disorder Society Task Force report on the Hoehn and Yahr staging scale. Mov Disord. 2004;19(9):1020-1028.

## How to Run
bash
python "Schwab and England Activities of Daily Living ADL Scale/scripts/main.py" --patient_id <PATIENT_ID>
