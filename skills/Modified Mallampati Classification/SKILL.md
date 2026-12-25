---
name: Modified Mallampati Classification
description: Classifies oropharyngeal airway visualization to predict difficult intubation, ranging from Class I (full visualization) to Class IV (only hard palate visible).
inputs:
  - name: mallampati_class
    type: integer
    description: "Modified Mallampati class (I-IV) based on oropharyngeal visualization during seated upright assessment with maximal mouth opening and tongue protrusion"
  - name: mouth_opening_cm
    type: float
    description: "Inter-incisor distance in centimeters (normal >=3 cm, limited <3 cm)"
  - name: thyromental_distance_cm
    type: float
    description: "Thyromental distance in centimeters (normal >=6.5 cm, short <6 cm)"
  - name: neck_mobility_degrees
    type: float
    description: "Total cervical flexion plus extension in degrees (normal >=80 degrees, reduced <80 degrees)"
  - name: mandibular_protrusion
    type: string
    description: "Whether patient can advance lower incisors beyond upper incisors (yes/no)"
  - name: obesity
    type: boolean
    description: "Whether the patient is obese (BMI >= 30 or clinical assessment)"
  - name: obstructive_sleep_apnea
    type: boolean
    description: "Whether the patient has a diagnosis of obstructive sleep apnea"
outputs:
  - name: mallampati_class
    type: integer
    description: "Modified Mallampati class (I-IV)"
  - name: mallampati_description
    type: string
    description: "Description of structures visible at this Mallampati class"
  - name: difficult_airway_risk
    type: string
    description: "Risk level for difficult intubation based on Mallampati class"
  - name: additional_risk_factors
    type: string
    description: "Summary of additional difficult airway risk factors identified"
  - name: clinical_recommendation
    type: string
    description: "Clinical recommendation based on overall airway assessment"
---

# Modified Mallampati Classification

## Description
The Modified Mallampati Classification (also known as the Mallampati-Samsoon classification) is a clinical assessment tool used to predict the ease of endotracheal intubation by evaluating the visibility of oropharyngeal structures. The patient is positioned seated upright with maximal mouth opening and full tongue protrusion, and the clinician classifies what structures are visible.

## Clinical Use Case
This classification is used during preoperative or pre-intubation airway assessment to identify patients at risk for difficult intubation. It is especially important in emergency and ICU settings where unexpected difficult airways can lead to life-threatening complications.

## Calculation Steps

### Modified Mallampati Classes:

| Class | Visible Structures | Intubation Difficulty |
|-------|-------------------|----------------------|
| I | Soft palate, uvula, fauces, anterior and posterior tonsillar pillars | Easy |
| II | Soft palate, uvula, fauces (pillars obscured by base of tongue) | Moderate |
| III | Soft palate and only base of uvula visible | Difficult |
| IV | Only hard palate visible (soft palate not visible at all) | Very Difficult |

### Additional Difficult Airway Risk Factors (LEMON Law & 3-3-2 Rule):
- **Mouth opening**: Limited if inter-incisor distance < 3 cm (normal >=3 cm, ideally >=4 cm)
- **Thyromental distance**: Short if < 6 cm (normal >=6.5 cm)
- **Neck mobility**: Reduced if total flexion plus extension < 80 degrees
- **Mandibular protrusion**: Difficult if unable to advance lower incisors beyond upper incisors (Class B or C)
- **Obesity**: BMI >= 30 kg/m²
- **Obstructive sleep apnea**: Independent risk factor for difficult airway

## Interpretation

- **Class I**: Low risk of difficult intubation; standard airway management expected
- **Class II**: Mildly increased risk; caution advised but standard approach usually sufficient
- **Class III**: Significantly increased risk of difficult intubation; prepare alternative airway devices and have a backup plan
- **Class IV**: High risk of difficult intubation; MUST have a difficult airway strategy including emergency surgical airway readiness

### Risk Stratification:
- Each increment in Mallampati class is associated with progressively higher odds of difficult intubation
- Mallampati Class IV carries the highest risk, with difficult intubation rates reported in 11-26% of cases
- The presence of additional risk factors (limited mouth opening, short thyromental distance, reduced neck mobility, obesity, OSA) exponentially increases difficulty

## References
1. Mallampati SR, et al. A clinical sign to predict difficult tracheal intubation. Can Anaesth Soc J. 1985;32(4):429-434.
2. Samsoon GL, Young JR. Difficult tracheal intubation: a retrospective study. Anaesthesia. 1987;42(5):487-490.
3. American Society of Anesthesiologists Task Force on Management of the Difficult Airway. Practice guidelines for management of the difficult airway. Anesthesiology. 2013;118(2):251-270.