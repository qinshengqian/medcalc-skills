---
name: Abbreviated Injury Score (AIS) for Inhalation Injury
description: Classifies inhalation injury severity based on bronchoscopic findings using the AIS grading scale (Grades 1-5).
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve bronchoscopy findings from the EHR database.
outputs:
  - name: ais_grade
    type: integer
    description: AIS grade from 1 to 5 indicating severity of inhalation injury (1=no injury, 5=mucosal sloughing/necrosis/obstruction).
  - name: ais_description
    type: string
    description: Text description of the AIS grade criteria matched to the patient's bronchoscopic findings.
  - name: clinical_interpretation
    type: string
    description: Clinical interpretation of the AIS grade including management recommendations.
---

# Abbreviated Injury Score (AIS) for Inhalation Injury

## Description
The Abbreviated Injury Score (AIS) for Inhalation Injury is a bronchoscopy-based grading system that classifies the severity of inhalation injury on a scale of 1 to 5. It is the most widely used grading system for inhalation injury and correlates well with mortality and gas exchange outcomes.

## Clinical Use Case
Use in adult patients with suspected inhalation injury undergoing flexible bronchoscopy. This scoring system helps clinicians:
- Systematically classify the severity of inhalation injury
- Determine the need for advanced imaging and ICU-level care vs. floor management
- Guide decisions regarding definitive airway management
- Predict clinical trajectory and prognosis

## Calculation Steps
1. Retrieve bronchoscopy examination report from the EHR for the given patient
2. Parse the free-text bronchoscopy findings for key terms
3. Match findings to the AIS grading criteria (evaluated from most severe to least severe):
   - **Grade 5**: Mucosal sloughing, necrosis, or endoluminal obstruction
   - **Grade 4**: Severe inflammation with friability, copious carbonaceous deposits, bronchorrhea, or obstruction
   - **Grade 3**: Moderate erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction
   - **Grade 2**: Minor or patchy areas of erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction
   - **Grade 1**: No carbonaceous deposits, erythema, edema, bronchorrhea, or obstruction (normal bronchoscopy)
4. Assign the highest grade for which criteria are met
5. Provide clinical interpretation based on the assigned grade

## Interpretation
| AIS Grade | Severity | Bronchoscopic Findings | Clinical Implications |
|-----------|----------|----------------------|----------------------|
| 1 | No injury | Normal bronchoscopy | No specific inhalation treatment needed |
| 2 | Mild | Minor/patchy erythema, carbonaceous deposits, bronchorrhea, or obstruction | Close observation; may manage on floor |
| 3 | Moderate | Moderate erythema, carbonaceous deposits, bronchorrhea, or obstruction | ICU observation; anticipate potential airway compromise |
| 4 | Severe | Severe inflammation with friability, copious carbonaceous deposits, bronchorrhea, or obstruction | ICU care; secure airway; aggressive pulmonary toilet |
| 5 | Critical | Mucosal sloughing, necrosis, or endoluminal obstruction | ICU care; definitive airway management; consider advanced ventilation strategies (HFPV, ECMO) |

**Important**: High AIS severity alone should not dictate management decisions, which should always be made in conjunction with history, physical exam, and laboratory findings.

## How to Run
bash
python Abbreviated Injury Score AIS for Inhalation Injury/scripts/main.py --patient_id <PATIENT_ID>


## References
- Endorf FW, Gamelli RL. Inhalation injury, pulmonary perturbations, and fluid resuscitation. J Burn Care Res. 2007;28(1):80-83.
- Carr JA, Phillips BD, Bowling WM. The utility of bronchoscopy after inhalation injury. J Surg Res. 2009;153(1):89-95.
- Mlcak RP, Saffle JR. Inhalation injury. In: UpToDate. Retrieved from https://www.uptodate.com/
- MDCalc: Abbreviated Injury Score (AIS) for Inhalation Injury. https://www.mdcalc.com/calc/4056/abbreviated-injury-score-ais-inhalation-injury