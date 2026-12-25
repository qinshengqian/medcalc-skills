---
name: Pain Assessment in Advanced Dementia Scale (PAINAD)
description: Observational pain assessment tool for patients with advanced dementia who cannot self-report pain
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: breathing_score
    type: integer
    description: Breathing component score (0-2)
  - name: negative_vocalization_score
    type: integer
    description: Negative vocalization component score (0-2)
  - name: facial_expression_score
    type: integer
    description: Facial expression component score (0-2)
  - name: body_language_score
    type: integer
    description: Body language component score (0-2)
  - name: consolability_score
    type: integer
    description: Consolability component score (0-2)
  - name: painad_total
    type: integer
    description: Total PAINAD score (0-10)
  - name: pain_severity
    type: string
    description: Pain severity interpretation (mild/moderate/severe)
---

# Pain Assessment in Advanced Dementia Scale (PAINAD)

## Description
The PAINAD scale is a validated observational tool for assessing pain in patients with advanced dementia or cognitive impairment who cannot reliably self-report pain. It evaluates five behavioral indicators of pain over a 5-minute observation period.

## Clinical Use Case
Use PAINAD when:
- Patient has cognitive impairment (dementia, delirium with dementia) and cannot self-report pain
- Patient exhibits behavioral signs suggestive of pain (agitation, vocalizations, grimacing)
- Patient is non-verbal or has limited communication ability
- Standard pain scales (NRS, VAS) are not feasible

## Calculation Steps

Each of the 5 items is scored 0-2:

### 1. Breathing
- 0 = Normal (regular breathing pattern, no respiratory distress)
- 1 = Occasional labored breathing (episodic shortness of breath, irregular breathing)
- 2 = Noisy labored breathing (loud, raspy, or wheezy respirations)

### 2. Negative Vocalization
- 0 = None
- 1 = Occasional moan or groan (low-level vocalizations)
- 2 = Repeated troubled calling out (loud moaning, crying, screaming)

### 3. Facial Expression
- 0 = Smiling or inexpressive
- 1 = Sad, frightened, or frowning
- 2 = Facial grimacing (tight squeezing of eyes, furrowed brow, open mouth)

### 4. Body Language
- 0 = Relaxed
- 1 = Tense, distressed pacing, fidgeting
- 2 = Rigid, fists clenched, knees pulled up, pulling away

### 5. Consolability
- 0 = No need to console
- 1 = Distracted or reassured by voice or touch
- 2 = Unable to console, comfort, or distract

**Total Score** = Sum of all 5 items (range 0-10)

## Interpretation
- **1-3**: Mild pain — consider non-pharmacologic interventions; reassess
- **4-6**: Moderate pain — pharmacologic intervention likely needed; reassess after intervention
- **7-10**: Severe pain — urgent pharmacologic intervention; reassess frequently

## How to Run
bash
python "Pain Assessment in Advanced Dementia Scale (PAINAD)/scripts/main.py" --patient_id <PATIENT_ID>

With bedside observations not captured in EHR:
bash
python "Pain Assessment in Advanced Dementia Scale (PAINAD)/scripts/main.py" --patient_id <PATIENT_ID> --observation_text "moaning, brow furrowing, fidgety"


## References
- Warden V, Hurley AC, Volicer L. Development and psychometric evaluation of the Pain Assessment in Advanced Dementia (PAINAD) scale. J Am Med Dir Assoc. 2003;4(1):9-15.
- Herr K, et al. Pain assessment in the nonverbal patient: position statement with clinical practice recommendations. Pain Manag Nurs. 2006;7(2):44-52.