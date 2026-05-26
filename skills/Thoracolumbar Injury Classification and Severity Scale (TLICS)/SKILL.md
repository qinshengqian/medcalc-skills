---
name: Thoracolumbar Injury Classification and Severity Scale (TLICS)
description: Classifies thoracolumbar spine injuries based on injury morphology, posterior ligamentous complex (PLC) integrity, and neurologic status to guide surgical vs. non-surgical management.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: injury_morphology_score
    type: integer
    description: Score based on injury morphology (1=compression, 2=burst, 3=translation/rotation, 4=distraction).
  - name: plc_score
    type: integer
    description: Score based on posterior ligamentous complex integrity (0=intact, 2=indeterminate, 3=disrupted).
  - name: neurologic_status_score
    type: integer
    description: Score based on neurologic status (0=intact, 2=nerve root or complete cord, 3=incomplete cord or cauda equina).
  - name: tlics_total
    type: integer
    description: Total TLICS score (sum of morphology + PLC + neurologic scores).
  - name: recommendation
    type: string
    description: Management recommendation based on total score (≤3 = non-operative, 4 = indeterminate, ≥5 = operative).
---

# Thoracolumbar Injury Classification and Severity Scale (TLICS)

## Description
The TLICS system provides a standardized method for classifying thoracolumbar spine injuries (T1–L5) to guide treatment decisions. It integrates three key parameters: injury morphology, posterior ligamentous complex (PLC) integrity, and neurologic status. The total score determines whether operative or non-operative management is recommended.

## Clinical Use Case
- Used in the evaluation of thoracolumbar spine injuries (T1–L5) identified on CT or MRI imaging.
- Helps determine the need for surgical fixation versus conservative management.
- Particularly useful in trauma patients with thoracolumbar spine injuries where treatment decisions must balance stability, neurologic risk, and functional outcomes.
- Important for coordinating care when multiple spinal injuries are present (e.g., concurrent cervical and thoracolumbar injuries).

## Calculation Steps

### Step 1: Injury Morphology (1–4 points)
| Score | Morphology |
|-------|-----------|
| 1 | Compression (anterior wedge compression, lateral compression, endplate fracture without retropulsion) |
| 2 | Burst (vertebral body burst fracture with retropulsion, comminution of the vertebral body) |
| 3 | Translation/Rotation (facet dislocation, fracture-dislocation, rotational malalignment, translational instability) |
| 4 | Distraction (hyperextension distraction, disruption of the anterior and posterior columns with longitudinal separation) |

### Step 2: Posterior Ligamentous Complex (PLC) Integrity (0–3 points)
| Score | PLC Status |
|-------|-----------|
| 0 | Intact (no radiographic evidence of PLC injury; normal interspinous distance, intact spinous processes and laminae) |
| 2 | Indeterminate (equivocal imaging findings, possible PLC injury on CT; MRI may be needed for confirmation) |
| 3 | Disrupted (widened interspinous distance, facet malalignment/perching, spinous process fracture with splaying, disruption of interspinous or supraspinous ligaments on MRI) |

### Step 3: Neurologic Status (0–3 points)
| Score | Neurologic Status |
|-------|------------------|
| 0 | Intact (normal neurologic examination, no motor or sensory deficits) |
| 2 | Nerve root injury (radiculopathy) OR complete cord injury (ASIA A) |
| 3 | Incomplete cord injury (ASIA B–D) OR cauda equina syndrome |

### Step 4: Total Score and Recommendation
| Total Score | Recommendation |
|------------|---------------|
| ≤ 3 | Non-operative management |
| 4 | Indeterminate (consider patient factors, MRI findings, and clinical judgment) |
| ≥ 5 | Operative management (surgical stabilization) |

## Interpretation
- **TLICS ≤ 3**: Non-operative management is typically appropriate. These injuries are generally stable and can be managed with external immobilization (e.g., TLSO brace) and progressive mobilization.
- **TLICS = 4**: Treatment is equivocal. Decision should factor in patient comorbidities, imaging uncertainty, functional demands, and clinical judgment. MRI may be helpful to clarify PLC integrity.
- **TLICS ≥ 5**: Operative management is strongly recommended. These injuries are unstable and warrant surgical stabilization to prevent deformity progression, neurologic deterioration, and to restore spinal alignment.

## References
- Vaccaro AR, Lehman RA, Hurlbert RJ, et al. A New Classification of Thoracolumbar Injuries: The Importance of Injury Morphology, the Integrity of the Posterior Ligamentous Complex, and Neurologic Status. *Spine*. 2005;30(20):2325-2333.
- Vaccaro AR, Baron EM, Sanfilippo J, et al. Reliability of a Novel Classification System for Thoracolumbar Injuries: The Thoracolumbar Injury Severity Score. *J Bone Joint Surg Am*. 2006;88(7):1462-1469.
- Lee JY, Vaccaro AR, Lim MR, et al. Thoracolumbar Injury Classification and Severity Score: A New Paradigm for the Treatment of Thoracolumbar Spine Trauma. *J Orthop Sci*. 2005;10(6):579-586.

## How to Run
bash
python "Thoracolumbar Injury Classification and Severity Scale (TLICS)/scripts/main.py" --patient_id <PATIENT_ID>