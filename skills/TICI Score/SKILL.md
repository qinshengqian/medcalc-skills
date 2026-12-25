---
name: TICI Score
description: Thrombolysis in Cerebral Infarction (TICI) grading system to assess angiographic reperfusion after endovascular therapy for acute ischemic stroke.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: tici_grade
    type: string
    description: The TICI reperfusion grade (0, 1, 2a, 2b, 2c, or 3)
  - name: tici_description
    type: string
    description: Description of what the TICI grade signifies
  - name: interpretation
    type: string
    description: Clinical interpretation of the reperfusion result
---

# TICI Score

## Description
The Thrombolysis in Cerebral Infarction (TICI) grading system is used to describe the degree of reperfusion achieved after endovascular therapy (mechanical thrombectomy) for acute ischemic stroke. It is assessed on the final angiographic run following the intervention.

## Clinical Use Case
The TICI Score is used after mechanical thrombectomy to:
- Formally grade the angiographic reperfusion outcome
- Determine whether the revascularization was successful (TICI 2b-3 = successful)
- Guide post-procedural management and monitoring intensity
- Inform prognostication for neurological recovery
- Determine if additional intervention may be warranted (e.g., for TICI 0-2a)

## Calculation Steps
The TICI grade is determined by reviewing the final angiographic runs after endovascular therapy and assessing the percentage of the affected vascular territory that shows restored perfusion:

1. Query the EHR for interventional radiology examination reports (cerebral angiography and mechanical thrombectomy) for the patient
2. Parse the exam findings and conclusions for descriptions of reperfusion
3. Assign the TICI grade based on the following criteria:
   - **Grade 0**: No perfusion — No antegrade flow beyond the occlusion site
   - **Grade 1**: Penetration with minimal perfusion — Contrast penetrates past the occlusion but fails to opacify the entire vascular bed distal to the occlusion
   - **Grade 2a**: Partial perfusion — Less than two-thirds of the ischemic territory is perfused
   - **Grade 2b**: Partial perfusion — Two-thirds or more of the ischemic territory is perfused
   - **Grade 2c**: Near-complete perfusion — Near-complete reperfusion except for minimal residual distal branch occlusions; all major branches opacified
   - **Grade 3**: Complete perfusion — Complete antegrade flow with full opacification of the entire vascular territory
4. Key phrases from procedure reports map to TICI grades:
   - "no perfusion", "no flow", "persistent occlusion" → TICI 0
   - "minimal perfusion", "penetration without perfusion" → TICI 1
   - "partial reperfusion", "less than two-thirds", "<50%" → TICI 2a
   - "substantial reperfusion", "greater than 50%", "exceeding 50%", "two-thirds or more" → TICI 2b
   - "near-complete reperfusion", "small residual distal branch occlusions", "near complete", "minimal residual" → TICI 2c
   - "complete reperfusion", "full restoration", "complete flow" → TICI 3

## Interpretation
- **TICI 0-1**: Unsuccessful reperfusion; poor prognosis; consider additional intervention if feasible
- **TICI 2a**: Partial reperfusion (<2/3 territory); suboptimal result; close monitoring for deterioration; consider additional intervention
- **TICI 2b**: Substantial reperfusion (≥2/3 territory); successful outcome; favorable prognosis; standard post-thrombectomy monitoring
- **TICI 2c**: Near-complete reperfusion (all major branches with only small distal branch occlusions); excellent outcome; prognosis comparable to TICI 3; standard monitoring; associated with highest rates of functional independence among non-TICI 3 grades
- **TICI 3**: Complete reperfusion; optimal result; best prognosis; standard monitoring

**Successful reperfusion** is generally defined as TICI 2b or 3, which is associated with improved functional outcomes.

## References
- Higashida RT, Fugate JA, et al. Trial design and reporting standards for intra-arterial cerebral thrombolysis for acute ischemic stroke. J Vasc Interv Radiol. 2003;14(9 Pt 2):S493-S494.
- Zaidat OO, Yoo AJ, et al. Recommendations on angiographic revascularization grading standards for acute ischemic stroke: a consensus statement. Stroke. 2013;44(9):2650-2663.

## How to Run
bash
python TICI\ Score/scripts/main.py --patient_id <PATIENT_ID>
