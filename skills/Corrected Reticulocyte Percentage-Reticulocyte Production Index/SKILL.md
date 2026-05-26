---
name: Corrected Reticulocyte Percentage / Reticulocyte Production Index (RPI)
description: Calculates the corrected reticulocyte percentage and reticulocyte production index to assess bone marrow response to anemia
inputs:
  - name: reticulocyte_percentage
    type: float
    description: Reticulocyte percentage from CBC (%)
  - name: hematocrit
    type: float
    description: Patient hematocrit (%)
  - name: gender
    type: string
    description: Patient gender (male/female) to determine normal hematocrit reference
outputs:
  - name: corrected_reticulocyte_percentage
    type: float
    description: Reticulocyte percentage corrected for degree of anemia (%)
  - name: maturation_time
    type: float
    description: Reticulocyte maturation time correction factor based on hematocrit
  - name: reticulocyte_production_index
    type: float
    description: RPI value indicating adequacy of bone marrow response
---

# Corrected Reticulocyte Percentage / Reticulocyte Production Index (RPI)

## Description
The Corrected Reticulocyte Percentage (CRP) and Reticulocyte Production Index (RPI) are calculations used to determine whether the bone marrow is appropriately responding to anemia. The raw reticulocyte percentage can be misleading in anemic patients because it does not account for the reduced total RBC count. These corrections provide a more accurate assessment of erythropoietic activity.

## Clinical Use Case
- Evaluating adequacy of bone marrow response in anemic patients
- Distinguishing hypoproliferative anemia (e.g., iron deficiency, anemia of chronic disease) from appropriate marrow response (e.g., hemolytic anemia, acute blood loss)
- Particularly important in patients with sickle cell disease where chronic hemolysis should trigger an elevated reticulocyte count

## Calculation Steps

### Step 1: Corrected Reticulocyte Percentage (CRP)
CRP = Reticulocyte % × (Patient Hct / Normal Hct)

Normal Hct reference values:
- Adult males: 45%
- Adult females: 42%

### Step 2: Determine Maturation Time Correction
Based on the patient's hematocrit:
| Hematocrit (%) | Maturation Time (days) |
|----------------|----------------------|
| ≥ 40           | 1.0                  |
| 35–39          | 1.5                  |
| 25–34          | 2.0                  |
| 15–24          | 2.5                  |
| < 15           | 3.0                  |

### Step 3: Reticulocyte Production Index (RPI)
RPI = CRP / Maturation Time

## Interpretation
- **RPI > 2.0–3.0**: Appropriate bone marrow response (suggests hemolytic anemia or acute blood loss)
- **RPI < 2.0**: Inadequate bone marrow response (suggests hypoproliferative anemia such as iron deficiency, anemia of chronic disease, or aplastic process)
- **RPI < 1.0**: Markedly hypoproliferative; marrow is failing to compensate for the degree of anemia

## How to Run
bash
python "Corrected Reticulocyte Percentage-Reticulocyte Production Index/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Hillman RS, Finch CA. Red Cell Manual. 7th ed. Philadelphia: FA Davis; 1996.
- Colon-Otero G, et al. Reticulocyte production index in clinical practice. Mayo Clin Proc. 1987.
- MDCalc - Reticulocyte Production Index
