---
name: Focused Assessment with Sonography for Trauma (FAST)
description: Bedside ultrasound assessment for free fluid in the pericardial, abdominal, and pelvic spaces in trauma patients. Identifies hemopericardium, hemoperitoneum, and guides emergent surgical decision-making.
inputs:
  - name: pericardial_effusion
    type: boolean
    description: Presence or absence of pericardial effusion on subxiphoid/cardiac view
  - name: ruq_fluid
    type: boolean
    description: Presence or absence of free fluid in Morison's pouch (right upper quadrant)
  - name: luq_fluid
    type: boolean
    description: Presence or absence of free fluid in splenorenal recess (left upper quadrant)
  - name: suprapubic_fluid
    type: boolean
    description: Presence or absence of free fluid in suprapubic/pelvic window
  - name: right_thorax_fluid
    type: boolean
    description: Presence or absence of fluid in right hemithorax (eFAST extension)
  - name: left_thorax_fluid
    type: boolean
    description: Presence or absence of fluid in left hemithorax (eFAST extension)
  - name: right_pneumothorax
    type: boolean
    description: Presence or absence of right pneumothorax (eFAST extension)
  - name: left_pneumothorax
    type: boolean
    description: Presence or absence of left pneumothorax (eFAST extension)
outputs:
  - name: fast_result
    type: string
    description: Overall FAST result (Positive or Negative)
  - name: positive_windows
    type: string
    description: List of windows showing free fluid
  - name: clinical_interpretation
    type: string
    description: Clinical interpretation and recommended next steps
---

# Focused Assessment with Sonography for Trauma (FAST)

## Description
The FAST exam is a rapid, bedside ultrasound examination used to detect free fluid in the abdomen, pelvis, and pericardium in trauma patients. The extended FAST (eFAST) adds evaluation of the thorax for hemothorax and pneumothorax. It is a critical decision-making tool in the initial assessment of blunt and penetrating trauma.

## Clinical Use Case
- Any trauma patient with hemodynamic instability or concerning mechanism
- Blunt abdominal trauma with unknown injury pattern
- Penetrating torso trauma
- Patients who cannot provide a reliable abdominal examination (altered mental status, distracting injuries)
- Decision-making for operative vs. non-operative management
- Serial reassessment in initially negative exams

## Calculation Steps
1. **Subxiphoid/Cardiac View**: Evaluate for pericardial effusion (anechoic fluid surrounding the heart). Tamponade physiology requires immediate intervention.
2. **RUQ / Morison's Pouch**: Evaluate the hepatorenal space for free fluid (most sensitive abdominal window for hemoperitoneum).
3. **LUQ / Splenorenal Recess**: Evaluate the splenorenal space for free fluid. Also check subphrenic space.
4. **Suprapubic/Pelvic View**: Evaluate for free fluid in the pelvis (most dependent portion of the abdomen in supine patients).
5. **eFAST Thoracic Views** (if performed): Evaluate for hemothorax (fluid above diaphragm) and pneumothorax (absent lung sliding).

A FAST exam is **Positive** if any window demonstrates free fluid. A Positive FAST in an unstable patient is an indication for emergent operative exploration.

## Interpretation

| Finding | Interpretation |
|---------|---------------|
| Positive FAST in hemodynamically unstable patient | Indication for emergent laparotomy; source is likely hemoperitoneum from solid organ or vascular injury |
| Positive FAST in stable patient | Further characterization with CT; may still require operative management depending on injury grade |
| Pericardial effusion | Possible hemopericardium/tamponade; requires immediate intervention (pericardiocentesis or thoracotomy) |
| Negative FAST in unstable patient | Consider other sources (thoracic, retroperitoneal, pelvic, long-bone fractures); consider serial FAST or diagnostic peritoneal aspiration |
| Negative FAST in stable patient | Low suspicion for significant hemoperitoneum at this time; serial exams warranted |

**Sensitivity**: ~85-90% for clinically significant hemoperitoneum in blunt trauma (lower in early or low-volume bleeding).
**Specificity**: ~95-98% for hemoperitoneum.

**Important Limitations**:
- FAST detects FREE FLUID, not the specific organ injury
- May miss retroperitoneal bleeding
- May miss hollow viscus injury (minimal fluid initially)
- May miss diaphragmatic injuries
- Small volumes of fluid (<200 mL) may not be detected
- Operator-dependent; requires training and experience

## References
1. Rozycki GS, et al. Surgeon-performed ultrasound for the assessment of truncal injuries. Ann Surg. 1998.
2. ATLS 10th Edition, American College of Surgeons.
3. Scalea TM, et al. FAST (Focused Assessment with Sonography for Trauma) - ACEP guidelines.
4. Nandipati KC, et al. Extended FAST in trauma. Emerg Med J. 2011.

## How to Run
bash
python "Focused Assessment with Sonography for Trauma (FAST)/scripts/main.py" --patient_id <PATIENT_ID>
