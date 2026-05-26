---
name: Modified Rankin Score-9Q (mRS-9Q)
description: Assesses pre-stroke or baseline level of functional independence using a structured 9-question questionnaire mapped to the Modified Rankin Scale (mRS 0-6).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for admission records containing baseline functional status information.
outputs:
  - name: mrs_score
    type: integer
    description: The Modified Rankin Scale score (0-6) derived from the 9-question algorithm. 0 = no symptoms, 1 = no significant disability despite symptoms, 2 = slight disability, 3 = moderate disability, 4 = moderately severe disability, 5 = severe disability, 6 = dead.
---

# Modified Rankin Score-9Q (mRS-9Q)

## Description
The mRS-9Q is a validated structured questionnaire that determines a patient's Modified Rankin Scale (mRS) score through nine hierarchically ordered yes/no questions. It was developed to provide a simple and reliable method for determining the mRS score in neurosurgical and neurological patients. The algorithm errs on the side of greater disability when responses are ambiguous.

## Clinical Use Case
- Assessing pre-stroke baseline functional status in acute stroke patients to inform reperfusion therapy decisions
- Evaluating functional outcomes after stroke or other neurological events
- Framing goals-of-care discussions by establishing baseline independence
- Guiding rehabilitation planning and disposition decisions

## Calculation Steps
1. Query the patient's admission record from the EHR database, specifically the `personal_history`, `present_illness`, and `document_content` fields which contain baseline functional status information.
2. Parse the narrative text for keywords and phrases indicating functional independence or dependence across nine domains:
   - Q1: Presence of bothersome symptoms (Yes = has symptoms)
   - Q2: Ability to perform same work as before (Yes = can still work)
   - Q3: Ability to keep up with hobbies (Yes = can still do hobbies)
   - Q4: Maintenance of social ties (Yes = maintained social ties)
   - Q5: Need for help with IADLs (Yes = needs IADL help)
   - Q6: Need for help with shopping or local travel (Yes = needs help)
   - Q7: Need for another person to help with walking (Yes = needs walking help)
   - Q8: Need for help with eating, toileting, or bathing (Yes = needs basic ADL help)
   - Q9: Being bedbound and requiring constant nursing care (Yes = bedbound)
3. Map each domain to a Yes/No response based on the documented functional status, using correct question semantics:
   - Q1, Q5-Q9: keywords indicating disability → "Yes"
   - Q2-Q4: keywords indicating independence → "Yes" (these questions ask about retained abilities)
4. Apply the validated branching scoring algorithm:
   - Q1=No → mRS 0 (no symptoms)
   - Q1=Yes, Q2=Yes → mRS 1 (symptoms but can work)
   - Q1=Yes, Q2=No, Q3=Yes → mRS 2 (can't work but can do hobbies)
   - Q1=Yes, Q2=No, Q3=No, Q4=Yes → mRS 2 (can't do hobbies but social ties intact)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=No → mRS 3 (lost social ties but independent in IADLs)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=Yes, Q6=No → mRS 3 (needs IADL help but independent shopping/travel)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=Yes, Q6=Yes, Q7=No → mRS 4 (needs help shopping but can walk)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=Yes, Q6=Yes, Q7=Yes, Q8=No → mRS 4 (needs help walking but independent in basic ADLs)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=Yes, Q6=Yes, Q7=Yes, Q8=Yes, Q9=No → mRS 5 (needs basic ADL help but not bedbound)
   - Q1=Yes, Q2=No, Q3=No, Q4=No, Q5=Yes, Q6=Yes, Q7=Yes, Q8=Yes, Q9=Yes → mRS 5 (bedbound, constant nursing care)

## Interpretation
| Score | Category | Description |
|-------|----------|-------------|
| 0 | No symptoms | No symptoms at all; fully independent |
| 1 | No significant disability | Able to carry out all usual activities despite symptoms |
| 2 | Slight disability | Unable to carry out some previous activities but independent for ADLs |
| 3 | Moderate disability | Requires some help but able to walk without assistance |
| 4 | Moderately severe disability | Unable to walk and attend to bodily needs without assistance |
| 5 | Severe disability | Bedridden, incontinent, requiring constant nursing care |
| 6 | Dead | — |

A pre-stroke mRS of 0-1 strongly supports aggressive reperfusion therapy (thrombolysis and/or thrombectomy). An mRS of 2-3 warrants individualized risk-benefit discussion. An mRS ≥4 raises significant concerns about futility and goals of care.

## How to Run
bash
python "Modified Rankin Score-9Q (mRS-9Q)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Patel N, Rao VA, Hellerman-Spargo G, et al. Simple and reliable determination of the modified Rankin Scale score in neurosurgical and neurological patients: the mRS-9Q. Neurosurgery. 2012;71(5):971-975.
- Saver JL, et al. Standardized Nomenclature for Modified Rankin Scale. Stroke. 2021.
- MDCalc: Modified Rankin Score-9Q (mRS-9Q). https://www.mdcalc.com/calc/10430/modified-rankin-score-9q-mrs