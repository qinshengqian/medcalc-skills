---
name: HINTS for Stroke in Acute Vestibular Syndrome
description: Identifies potential stroke in patients with acute vestibular syndrome (AVS) using a 3-step bedside oculomotor examination (Head Impulse, Nystagmus, Test of Skew).
inputs:
  - name: head_impulse
    type: string
    description: Result of horizontal head impulse test (h-HIT) - 'abnormal' or 'normal/untestable'
  - name: nystagmus
    type: string
    description: Observation of nystagmus - 'direction-fixed horizontal' or 'direction-changing horizontal/untestable'
  - name: skew_deviation
    type: string
    description: Test of skew result - 'absent' or 'present/untestable'
outputs:
  - name: hints_result
    type: string
    description: "Classification as 'Dangerous' (central lesion/stroke likely) or 'Benign' (peripheral vestibular disorder)"
  - name: reasons
    type: string
    description: List of central features identified that contribute to the classification
---

# HINTS for Stroke in Acute Vestibular Syndrome

## Description
The HINTS exam is a 3-step bedside oculomotor examination that helps differentiate central causes (such as posterior circulation stroke) from peripheral vestibular causes in patients presenting with acute vestibular syndrome (AVS). It has been shown to be more sensitive for stroke detection than early MRI diffusion-weighted imaging in AVS patients.

## Clinical Use Case
Use this calculator when evaluating a patient with acute vestibular syndrome (continuous vertigo/dizziness of acute onset with nystagmus and/or nausea/vomiting) to determine whether the cause is likely peripheral (benign) or central (dangerous, e.g., stroke).

## Calculation Steps
The HINTS exam evaluates three components:

1. **Head Impulse Test (h-HIT)**: Rapidly turn the patient's head horizontally. An *abnormal* result (corrective saccade present) suggests a **peripheral** cause. A *normal* result (no corrective saccade) in the setting of AVS suggests a **central** cause.

2. **Nystagmus**: Observe the direction of spontaneous nystagmus. *Direction-fixed* horizontal nystagmus suggests a **peripheral** cause. *Direction-changing* horizontal nystagmus suggests a **central** cause.

3. **Test of Skew**: Perform the alternate cover test. *Absent* skew deviation suggests a **peripheral** cause. *Present* vertical skew deviation suggests a **central** cause.

### Interpretation Rule
- If **any one** of the three components suggests a central cause, the exam is classified as **"Dangerous"** (central lesion likely → stroke alert).
- Only when **all three** components suggest a peripheral cause is the exam classified as **"Benign"** (peripheral vestibular disorder).

| Component | Peripheral (Benign) | Central (Dangerous) |
|-----------|---------------------|---------------------|
| Head Impulse | Abnormal | Normal/Untestable |
| Nystagmus | Direction-fixed horizontal | Direction-changing horizontal/Untestable |
| Test of Skew | Absent | Present/Untestable |

## Interpretation
- **Benign (Peripheral)**: All three findings point to peripheral vestibular pathology. Investigation and management can be directed at peripheral causes (e.g., vestibular neuritis). Note: vestibular suppressants should be used sparingly as they can impede recovery.
- **Dangerous (Central)**: Any single central finding warrants urgent stroke workup including neuroimaging. These patients should generally be admitted for neuroimaging and appropriate directed therapies.

### Important Exception
Acute ischemia of the anterior inferior cerebellar artery (AICA) territory can produce a "benign" HINTS examination. Consider this in patients with vascular risk factors, sudden-onset symptoms, or concurrent ipsilateral hearing loss.

### Critical Caveat
HINTS does not replace a detailed history and general neurological examination. Care must be taken not to ignore other non-vestibular diagnoses. The presence of additional neurological deficits (e.g., hemiparesis, aphasia, facial droop) independently raises concern for stroke regardless of HINTS results.

## How to Run
bash
python "HINTS for Stroke in Acute Vestibular Syndrome/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Kattah JC, Talkad AV, Wang DZ, Hsieh YH, Newman-Toker DE. HINTS to diagnose stroke in the acute vestibular syndrome: three-step bedside oculomotor examination more sensitive than early MRI diffusion-weighted imaging. Stroke. 2009;40(11):3504-3510.
- Newman-Toker DE, et al. Normal head impulse test in acute vestibular syndrome does not rule out stroke. Ann Neurol. 2008;63(5):575-576.