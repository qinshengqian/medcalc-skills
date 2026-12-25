---
name: Barnes Jewish Hospital Stroke Dysphagia Screen
description: Assesses ability to swallow without aspiration after stroke using a validated bedside screening tool.
inputs:
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score; GCS < 13 triggers screen failure
  - name: facial_asymmetry_or_weakness
    type: boolean
    description: Presence of facial asymmetry or weakness on exam
  - name: tongue_asymmetry_or_weakness
    type: boolean
    description: Presence of tongue asymmetry or weakness on exam
  - name: palatal_asymmetry_or_weakness
    type: boolean
    description: Presence of palatal asymmetry or weakness on exam
  - name: aspiration_during_water_test
    type: boolean
    description: Any signs of aspiration during the 3 oz water swallow test (only performed if all screening questions are NO)
outputs:
  - name: screen_result
    type: string
    description: "PASSED (low risk, regular diet) or FAILED (NPO, aspiration precautions, speech pathology referral)"
---

# Barnes Jewish Hospital Stroke Dysphagia Screen

## Description
The Barnes Jewish Hospital Stroke Dysphagia Screen (BJH-SDS) is a validated bedside screening tool used to identify dysphagia and aspiration risk in acute stroke patients. It is >90% sensitive for both dysphagia and aspiration. The screen can be performed by non-specialty trained healthcare providers.

## Clinical Use Case
Used in the emergency department or stroke unit to rapidly assess whether an acute stroke patient can safely swallow without risk of aspiration, guiding decisions about oral intake versus NPO status with speech pathology referral.

## Calculation Steps
1. **Screening Questions** (if ANY is YES → screen FAILED, do NOT proceed to water test):
   - Is GCS < 13?
   - Is facial asymmetry/weakness present?
   - Is tongue asymmetry/weakness present?
   - Is palatal asymmetry/weakness present?

2. **3 oz Water Test** (only if ALL screening questions are NO):
   - Administer 3 oz of water
   - Observe for any signs of aspiration (coughing, choking, wet voice, respiratory distress)
   - If ANY signs of aspiration → screen FAILED

3. **Interpretation**:
   - If all screening questions are NO and no aspiration during water test → screen PASSED
   - If any screening question is YES or aspiration observed → screen FAILED

## Interpretation
- **PASSED**: Swallow screen passed. Low risk of aspiration. Patient may be safely started on a regular diet without speech pathology evaluation.
- **FAILED**: Swallow screen failed. Patient is at risk for aspiration. Keep NPO, initiate aspiration precautions, and refer to speech pathology for formal evaluation.

## How to Run

python "Barnes Jewish Hospital Stroke Dysphagia Screen/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Edmiaston J, et al. A simple bedside stroke dysphagia screen, validated against videofluoroscopy. Journal of Neuroscience Nursing. 2013;45(3):E1-E7.
- Validated against videofluoroscopy with >90% sensitivity for dysphagia and aspiration.