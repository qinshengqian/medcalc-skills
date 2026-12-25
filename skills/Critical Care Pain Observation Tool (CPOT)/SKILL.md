---
name: Critical Care Pain Observation Tool (CPOT)
description: Rates critically ill patients' pain based on clinical observation across four behavioral domains (facial expression, body movements, muscle tension, compliance with ventilation). Designed for patients unable to self-report pain, particularly intubated ICU patients.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: cpot_score
    type: integer
    description: Total CPOT score ranging from 0 to 8
  - name: facial_expression_score
    type: integer
    description: Score for facial expression domain (0-2)
  - name: body_movements_score
    type: integer
    description: Score for body movements domain (0-2)
  - name: muscle_tension_score
    type: integer
    description: Score for muscle tension domain (0-2)
  - name: compliance_ventilation_score
    type: integer
    description: Score for compliance with ventilation domain (0-2)
  - name: interpretation
    type: string
    description: Clinical interpretation of the CPOT score
---

# Critical Care Pain Observation Tool (CPOT)

## Description
The Critical Care Pain Observation Tool (CPOT) is a validated behavioral pain assessment scale designed for critically ill patients who cannot self-report pain. It evaluates four domains: facial expression, body movements, muscle tension, and compliance with ventilation (for intubated patients) or vocalization (for non-intubated patients). Each domain is scored 0–2, yielding a total score of 0–8.

## Clinical Use Case
The CPOT is used in ICU settings for:
- Intubated or non-verbal patients unable to self-report pain
- Differentiating pain from sedation or other states (e.g., opioid-induced respiratory depression vs. uncontrolled pain)
- Guiding analgesic and sedation management decisions
- Serial monitoring of pain response to interventions

## Calculation Steps

### Domain 1: Facial Expression
- 0 = Relaxed, neutral
- 1 = Tense
- 2 = Grimacing

### Domain 2: Body Movements
- 0 = Absence of movements (does not necessarily mean absence of pain; consider other indicators)
- 1 = Protection (guarding, slow cautious movements)
- 2 = Restlessness (agitation, frequent position changes)

### Domain 3: Muscle Tension (assessed by passive flexion/extension)
- 0 = Relaxed
- 1 = Tense, rigid
- 2 = Very tense or rigid

### Domain 4: Compliance with Ventilation (intubated) OR Vocalization (non-intubated)

**For intubated patients:**
- 0 = Tolerating ventilation/movement
- 1 = Coughing but tolerating
- 2 = Fighting ventilator

**For non-intubated patients:**
- 0 = Talking in normal tone/no sound
- 1 = Sighing, moaning
- 2 = Crying out, sobbing

### Total Score
Sum all four domain scores (range: 0–8).

## Interpretation
- **CPOT ≤ 2**: Minimal to no pain likely present. Consider re-evaluation in the future.
- **CPOT > 2**: Unacceptable level of pain. Consider further or alternative analgesia and sedation.

### Important Clinical Considerations
- A low CPOT score does not exclude pain; it indicates absence of behavioral pain indicators.
- In patients with high opioid tolerance (e.g., opioid use disorder), behavioral cues may be blunted or conflated with withdrawal symptoms.
- CPOT must be interpreted in clinical context: vital signs, diagnoses, medication history, and withdrawal assessment tools (e.g., COWS) should be used alongside CPOT.
- Serial re-evaluation is crucial for appropriate pain management.

## References
- Gélinas C, et al. Validation of the Critical-Care Pain Observation Tool (CPOT) in adult ICU patients. Am J Crit Care. 2006;15(4):411-418.
- Gélinas C, et al. Pain assessment in the critically ill ventilated adult: validation of the Critical-Care Pain Observation Tool and physiologic indicators. Clin J Pain. 2007;23(6):497-505.
- Zhai Y, et al. The Diagnostic Accuracy of Critical Care Pain Observation Tool. J Pain Symptom Manage. 2020;60(3):624-633.
- MD Calc: https://www.mdcalc.com/calc/2144/critical-care-pain-observation-tool-cpot

## How to Run
To calculate the CPOT score for a specific patient, execute the following command:

bash
python "Critical Care Pain Observation Tool (CPOT)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Critical Care Pain Observation Tool (CPOT)/scripts/main.py" --patient_id P000418_8c4ed757


The script will:
1. Query the EHR database for the patient's vital signs, diagnoses, examination reports, laboratory results, and medication orders
2. Infer CPOT domain scores based on documented clinical observations
3. Calculate the total CPOT score and provide interpretation