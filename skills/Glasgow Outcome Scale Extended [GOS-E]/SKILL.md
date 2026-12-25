---
name: Glasgow Outcome Scale Extended [GOS-E]
description: Stratifies patient's functional outcome after acute brain injury into 8 categories ranging from Dead to Upper Good Recovery
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: gos_e_score
    type: integer
    description: GOS-E score from 1 (Dead) to 8 (Upper Good Recovery)
  - name: gos_e_category
    type: string
    description: Named category (e.g., Lower Severe Disability)
  - name: outcome_classification
    type: string
    description: Favorable (5-8) or Unfavorable (1-4)
---

# Glasgow Outcome Scale Extended [GOS-E]

## Description
The Extended Glasgow Outcome Scale (GOS-E) is a validated instrument that stratifies a patient's functional outcome after acute brain injury into 8 categories. It extends the original 5-category GOS by subdividing Severe Disability, Moderate Disability, and Good Recovery into upper and lower tiers, providing greater sensitivity to functional change.

## Clinical Use Case
The GOS-E is used to assess global outcome after traumatic or non-traumatic brain injury, including brain metastases and other intracranial pathologies. It is typically administered at discharge or follow-up but can also be applied during acute hospitalization to estimate the likely functional trajectory. It informs prognosis discussions, rehabilitation planning, and goals-of-care conversations.

## Calculation Steps
The GOS-E is determined via a structured interview assessing the following domains in sequence:

1. **Is the patient alive?** If No → Score 1 (Dead)
2. **Does the patient obey simple commands?** If No → Score 2 (Vegetative State) if not homebound; otherwise → Score 3 (Lower Severe Disability)
3. **Is the patient homebound?** If No, proceed to work/social functioning questions
4. **Can the patient be left alone at home?** If No → Score 4 (Upper Severe Disability)
5. **Has the patient returned to previous work/occupation in full capacity?** If Yes and no bothersome symptoms → Score 8 (Upper Good Recovery); if Yes but with symptoms → Score 7 (Lower Good Recovery)
6. **Is the patient able to work at all?** If Yes → Score 6 (Upper Moderate Disability); if No → Score 7 (Lower Good Recovery) if bothersome symptoms, else Score 8
7. **Bothersome symptoms?** Used to distinguish upper vs lower tiers within Good Recovery and Moderate Disability

### Scoring Summary
| Score | Category |
|-------|----------|
| 1 | Dead |
| 2 | Vegetative State |
| 3 | Lower Severe Disability |
| 4 | Upper Severe Disability |
| 5 | Lower Moderate Disability |
| 6 | Upper Moderate Disability |
| 7 | Lower Good Recovery |
| 8 | Upper Good Recovery |

- **Unfavorable Outcome**: Scores 1–4
- **Favorable Outcome**: Scores 5–8

## Interpretation
- **Score 1–2**: Dead or vegetative state; no meaningful interaction with environment
- **Score 3–4**: Severe disability; patient is dependent for daily activities but conscious. Lower SD = cannot be left alone; Upper SD = can be left alone but still requires significant assistance
- **Score 5–6**: Moderate disability; patient has some independence but is limited in work/social roles. Lower MD = homebound but can be left alone; Upper MD = not homebound but unable to return to full work
- **Score 7–8**: Good recovery; patient may have minor residual symptoms but can resume most activities. Lower GR = some bothersome symptoms; Upper GR = essentially symptom-free

## How to Run
bash
python "Glasgow Outcome Scale Extended [GOS-E]/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Wilson JT, Pettigrew LE, Teasdale GM. Structured interviews for the Glasgow Outcome Scale and the extended Glasgow Outcome Scale: guidelines for their use. Journal of Neurotrauma. 1998;15(8):573-585.
2. Jennett B, Bond M. Assessment of outcome after severe brain damage. Lancet. 1975;1(7905):480-484.
3. Wilson JT, Pettigrew LE, Teasdale GM. Emotional and cognitive consequences of head injury: A longitudinal study. Journal of Neurology, Neurosurgery & Psychiatry. 2000;69(2):224-227.