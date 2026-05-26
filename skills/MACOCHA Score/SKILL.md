---
name: MACOCHA Score
description: Predicts difficult intubation in ICU patients by integrating anatomic, pathologic, and operator-related risk factors.
inputs:
  - name: mallampati_class_iii_or_iv
    type: boolean
    description: Whether the Modified Mallampati class is III or IV (poor oropharyngeal visualization)
  - name: obstructive_sleep_apnea
    type: boolean
    description: Whether the patient has diagnosed obstructive sleep apnea syndrome
  - name: reduced_cervical_spine_mobility
    type: boolean
    description: Whether cervical spine mobility is reduced (total flexion plus extension <80 degrees)
  - name: limited_mouth_opening
    type: boolean
    description: Whether mouth opening is limited (inter-incisor distance <3 cm)
  - name: coma
    type: boolean
    description: Whether the patient is comatose (GCS <8 or unresponsive)
  - name: severe_hypoxemia
    type: boolean
    description: Whether the patient has severe hypoxemia (SpO2 <80%)
  - name: nonanesthesiologist_operator
    type: boolean
    description: Whether the operator performing intubation is a non-anesthesiologist
outputs:
  - name: macocha_score
    type: integer
    description: Total MACOCHA Score (0-12), where higher scores indicate greater difficulty of intubation
---

# MACOCHA Score

## Description
The MACOCHA Score is a validated clinical prediction tool designed to assess the risk of difficult intubation specifically in critically ill ICU patients. It integrates three categories of risk factors: patient-related anatomic factors (Mallampati class, sleep apnea, cervical spine mobility, mouth opening), pathology-related factors (coma, severe hypoxemia), and an operator-related factor (non-anesthesiologist performing the intubation).

## Clinical Use Case
This score should be used whenever an ICU patient requires endotracheal intubation, to systematically evaluate the anticipated difficulty and guide airway management strategy. A score ≥3 indicates high risk for difficult intubation and warrants escalation to a difficult airway strategy including video laryngoscopy as primary device, enhanced preoxygenation, and having backup rescue plans immediately available.

## Calculation Steps
The MACOCHA Score is calculated by summing the following components:

### Factors Related to Patient (Anatomic)
| Factor | Points |
|--------|--------|
| Mallampati class III or IV | +5 |
| Obstructive sleep apnea syndrome | +2 |
| Reduced mobility of cervical spine | +1 |
| Limited mouth opening (<3 cm) | +1 |

### Factors Related to Pathology (Physiologic)
| Factor | Points |
|--------|--------|
| Coma | +1 |
| Severe hypoxemia (SpO2 <80%) | +1 |

### Factor Related to Operator (Contextual)
| Factor | Points |
|--------|--------|
| Non-anesthesiologist | +1 |

**Total Score Range: 0–12**

## Interpretation
| Score Range | Risk Level | Recommendation |
|-------------|------------|----------------|
| 0–2 | Low risk | Standard intubation approach may be appropriate |
| 3–5 | Moderate risk | Consider difficult airway strategy; video laryngoscopy recommended |
| 6–12 | High risk | Full difficult airway strategy mandatory: video laryngoscopy as primary, enhanced preoxygenation, immediate availability of surgical airway backup, and senior/anesthesia involvement if possible |

## How to Run
To calculate the MACOCHA Score for a specific patient, run the following command:

bash
python "MACOCHA Score/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "MACOCHA Score/scripts/main.py" --patient_id P000413_a791c2e0


The script will automatically query the EHR database for the relevant clinical parameters and compute the MACOCHA Score.

## References
1. De Jong A, Molinari N, Terzi N, et al. Early identification of patients at risk for difficult intubation in the intensive care unit: development and validation of the MACOCHA score in a multicenter cohort study. Am J Respir Crit Care Med. 2013;187(8):832-839.
2. MDCalc MACOCHA Score: https://www.mdcalc.com/calc/10476/macocha-score
