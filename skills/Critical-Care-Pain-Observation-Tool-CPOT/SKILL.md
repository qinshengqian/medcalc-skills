---
name: Critical-Care Pain Observation Tool (CPOT)
description: A behavioral pain assessment tool for ICU patients who cannot self-report pain, evaluating facial expression, body movements, vocalization/ventilator compliance, and muscle tension.
inputs:
  - name: facial_expression
    type: string
    description: Observed facial expression - 'relaxed', 'tense', or 'grimacing'
  - name: body_movements
    type: string
    description: Observed body movements - 'none', 'slow_cautious', or 'restless'
  - name: vocalization
    type: string
    description: Vocalization or ventilator compliance - 'normal', 'sighing_moaning', or 'crying_fighting'
  - name: muscle_tension
    type: string
    description: Muscle tension on passive movement - 'no_resistance', 'resistance', or 'strong_resistance'
outputs:
  - name: cpot_score
    type: integer
    description: Total CPOT score (0-8), where >2 suggests pain
  - name: facial_expression_score
    type: integer
    description: Score for facial expression component (0-2)
  - name: body_movements_score
    type: integer
    description: Score for body movements component (0-2)
  - name: vocalization_score
    type: integer
    description: Score for vocalization/ventilator compliance component (0-2)
  - name: muscle_tension_score
    type: integer
    description: Score for muscle tension component (0-2)
  - name: interpretation
    type: string
    description: Clinical interpretation of the CPOT score
---

# Critical-Care Pain Observation Tool (CPOT)

## Description
The CPOT is a validated behavioral pain assessment tool designed for critically ill adults who cannot self-report pain. It evaluates four behavioral domains: facial expression, body movements, vocalization (or ventilator compliance for intubated patients), and muscle tension through passive range of motion. The total score ranges from 0 to 8.

## Clinical Use Case
The CPOT is specifically indicated for ICU patients who are unable to reliably self-report pain due to:
- Intubation and mechanical ventilation
- Altered mental status or sedation
- Cognitive impairment
- Delirium
- Fluctuating consciousness

It is particularly useful in distinguishing pain-related behaviors from other sources of distress, though clinicians should be aware that opioid withdrawal can produce overlapping behavioral signs.

## Calculation Steps

### Domain 1: Facial Expression (0-2)
- **0 points**: No muscular tension observed (relaxed, neutral expression)
- **1 point**: Presence of frowning, brow lowering, orbit tightening, or levator contraction
- **2 points**: All of the above plus eyelid tightly closed (grimacing)

### Domain 2: Body Movements (0-2)
- **0 points**: Does not move at all (completely still)
- **1 point**: Slow, cautious movements; touching/rubbing the pain site
- **2 points**: Pulling tubes, attempting to sit up, thrashing, or striking out

### Domain 3: Vocalization (extubated) / Ventilator Compliance (intubated) (0-2)
- **Extubated:**
  - **0 points**: Talking in normal tone or no sound
  - **1 point**: Sighing, moaning
  - **2 points**: Crying out, sobbing
- **Intubated:**
  - **0 points**: Easy adaptation to ventilator
  - **1 point**: Coughing but triggering ventilator occasionally
  - **2 points**: Fighting ventilator (asynchrony, dyssynchrony)

### Domain 4: Muscle Tension (evaluated by passive flexion/extension) (0-2)
- **0 points**: No resistance to passive movements (relaxed tone)
- **1 point**: Resistance to passive movements (increased tone)
- **2 points**: Strong resistance to passive movements; inability to complete them (rigid)

### Total Score
Sum of all four domain scores: **0 to 8**

## Interpretation
- **Score 0-2**: No significant pain indicated (consider other causes of distress such as anxiety, withdrawal, delirium)
- **Score >2**: Pain likely present; consider analgesic intervention and reassess within 30-60 minutes
- **Important caveat**: In patients with known opioid use disorder, withdrawal symptoms (diaphoresis, restlessness, mydriasis, rhinorrhea, yawning, tremor) can mimic or overlap with pain behaviors, potentially inflating the CPOT score. Clinical context and withdrawal-specific tools (e.g., COWS) should be used in conjunction.

## References
- Gelinas C, et al. Validation of the Critical-Care Pain Observation Tool (CPOT) in adult ICU patients. Am J Crit Care. 2006;15(4):429-437.
- Gelinas C, Johnston C. Pain assessment in the critically ill ventilated adult: validation of the Critical-Care Pain Observation Tool and physiologic indicators. Clin J Pain. 2007;23(6):497-505.
- Barr J, et al. Clinical Practice Guidelines for the Management of Pain, Agitation, and Delirium in Adult Patients in the Intensive Care Unit. Crit Care Med. 2013;41(1):263-306.

## How to Run

python Critical-Care-Pain-Observation-Tool-CPOT/scripts/main.py --patient_id <PATIENT_ID>
