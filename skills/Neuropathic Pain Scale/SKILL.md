---
name: Neuropathic Pain Scale (NPS)
description: Quantifies severity of neuropathic pain across 10 distinct pain qualities using patient self-report on 0-10 numeric rating scales.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: intense
    type: integer
    description: Pain intensity score (0-10)
  - name: sharp
    type: integer
    description: Sharp pain score (0-10)
  - name: hot
    type: integer
    description: Hot/burning pain score (0-10)
  - name: dull
    type: integer
    description: Dull pain score (0-10)
  - name: cold
    type: integer
    description: Cold pain score (0-10)
  - name: sensitive
    type: integer
    description: Sensitivity to light touch score (0-10)
  - name: itchy
    type: integer
    description: Itchy pain score (0-10)
  - name: unpleasant
    type: integer
    description: Unpleasantness score (0-10)
  - name: deep
    type: integer
    description: Deep pain intensity score (0-10, mark 0 if no deep pain)
  - name: surface
    type: integer
    description: Surface pain intensity score (0-10, mark 0 if no surface pain)
  - name: time_quality
    type: string
    description: Time quality category (constant background with breakthrough / constant single type / intermittent single type)
  - name: total_nps
    type: integer
    description: Total NPS score (sum of 10 numeric items, range 0-100)
---

# Neuropathic Pain Scale (NPS)

## Description
The Neuropathic Pain Scale (NPS) was developed by Galer and Jensen (1997) to assess distinct pain qualities specific to neuropathic pain. It consists of 10 items, each rated on a 0-10 scale, plus a categorical time quality descriptor. The NPS is designed for patients who have already been diagnosed with neuropathic pain and should NOT be used to determine whether a patient's pain is neuropathic in origin.

## Clinical Use Case
- Assessing and quantifying neuropathic pain severity in patients able to self-report
- Monitoring response to neuropathic pain treatments over time
- Differentiating pain qualities (e.g., burning vs. sharp vs. dull) to guide adjuvant medication selection
- Establishing baseline pain characteristics for patients with suspected neuropathic pain components

## Calculation Steps
1. Query the EHR for patient-reported pain characteristics from examination reports (exam_type = 'Pain assessment')
2. Extract 10 individual item scores (0-10 each) from the clinical findings text:
   - Intensity: How intense is the pain?
   - Sharp: How sharp is the pain? ('like a knife')
   - Hot: How hot is the pain? ('on fire')
   - Dull: How dull is the pain?
   - Cold: How cold is the pain? ('freezing')
   - Sensitive: How sensitive is the skin to light touch? ('raw skin')
   - Itchy: How itchy is the pain?
   - Unpleasant: How unpleasant is the pain? ('intolerable')
   - Deep: If the pain is deep, how intense is the deep pain? (0 if no deep pain)
   - Surface: If the pain is on the surface, how intense is the surface pain? (0 if no surface pain)
3. Determine the time quality category from the clinical narrative
4. Calculate total NPS score = sum of all 10 numeric items (range 0-100)

## Interpretation
- **Total NPS Score 0-100**: Higher scores indicate greater neuropathic pain severity
- **Individual item scores**: Guide specific treatment targets
  - High hot/burning scores → consider gabapentinoids (gabapentin, pregabalin) or SNRIs
  - High sharp/shooting scores → consider sodium channel blockers or gabapentinoids
  - High sensitivity/tactile allodynia → consider gabapentinoids, topical lidocaine
  - High unpleasantness → addresses affective pain component; may need multimodal approach
- **Surface > Deep pain**: Suggests cutaneous/nerve involvement rather than deep somatic pain
- **Time quality**: Constant background with breakthrough flares may require both long-acting and breakthrough analgesic strategies

## References
- Galer BS, Jensen MP. Development and preliminary validation of a pain measure specific to neuropathic pain: the Neuropathic Pain Scale. Neurology. 1997;48(2):332-338.
- Jensen MP, Gammaitoni AR, Olaleye DO, et al. The pain quality assessment scale: assessment of pain quality in carpal tunnel syndrome. J Pain. 2006;7(11):823-832.

## How to Run
bash
python "Neuropathic Pain Scale/scripts/main.py" --patient_id <PATIENT_ID>
