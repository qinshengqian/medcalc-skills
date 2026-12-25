---
name: Subaxial Injury Classification and Severity Scale (SLICS)
description: Classifies subaxial cervical spine injuries (C3–C7) based on injury morphology, discoligamentous complex integrity, and neurologic status to guide surgical vs. non-surgical management.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: injury_morphology_score
    type: integer
    description: Score based on injury morphology (0=no abnormality, 1=compression, 2=burst, 3=distraction, 4=rotation/translation).
  - name: dlc_score
    type: integer
    description: Score based on discoligamentous complex integrity (0=intact, 1=indeterminate, 2=disrupted).
  - name: neurologic_status_score
    type: integer
    description: Score based on neurologic status (0=intact, 1=nerve root, 2=complete cord, 3=incomplete cord, +1=continuous cord compression).
  - name: slics_total
    type: integer
    description: Total SLICS score (sum of morphology + DLC + neurologic scores).
  - name: recommendation
    type: string
    description: Management recommendation based on total score (≤3 = non-operative, 4 = indeterminate, ≥5 = operative).
---

# Subaxial Injury Classification and Severity Scale (SLICS)

## Description
The SLICS system provides a standardized method for classifying subaxial cervical spine injuries (C3–C7) to guide treatment decisions. It integrates three key parameters: injury morphology, discoligamentous complex (DLC) integrity, and neurologic status. The total score determines whether operative or non-operative management is recommended.

## Clinical Use Case
- Used in the evaluation of subaxial cervical spine injuries (C3–C7) identified on CT or MRI imaging.
- Helps determine the need for surgical fixation versus conservative management.
- Particularly useful in trauma patients with cervical spine injuries where treatment decisions must balance stability, neurologic risk, and functional outcomes.

## Calculation Steps

### Step 1: Injury Morphology (0–4 points)
| Score | Morphology |
|-------|-----------|
| 0 | No abnormality |
| 1 | Compression (simple wedge compression, vertebral body compression without burst) |
| 2 | Burst (vertebral body burst fracture with comminution, retropulsion) |
| 3 | Distraction (perched facet, hyperextension distraction injury) |
| 4 | Rotation/Translation (facet dislocation, bilateral facet dislocation, unilateral facet dislocation, fracture-dislocation, rotational malalignment, translation > 11° or 3.5 mm) |

### Step 2: Discoligamentous Complex (DLC) Integrity (0–2 points)
| Score | DLC Status |
|-------|-----------|
| 0 | Intact (no radiographic evidence of ligamentous injury) |
| 1 | Indeterminate (equivocal imaging findings, may need MRI for confirmation) |
| 2 | Disrupted (widened interspinous distance, facet malalignment, disc space widening, MRI evidence of ligament disruption) |

### Step 3: Neurologic Status (0–3 points, +1 modifier)
| Score | Neurologic Status |
|-------|------------------|
| 0 | Intact (normal neurologic examination) |
| 1 | Nerve root injury (radiculopathy) |
| 2 | Complete cord injury (ASIA A) |
| 3 | Incomplete cord injury (ASIA B–D) |
| +1 | Add 1 point if continuous spinal cord compression is present (in addition to the base score) |

### Step 4: Total Score and Recommendation
| Total Score | Recommendation |
|------------|---------------|
| ≤ 3 | Non-operative management |
| 4 | Indeterminate (consider patient factors, MRI findings) |
| ≥ 5 | Operative management (surgical fixation) |

## Interpretation
- **SLICS ≤ 3**: Non-operative management is typically appropriate. These injuries are generally stable and can be managed with external immobilization (e.g., collar, halo).
- **SLICS = 4**: Treatment is equivocal. Decision should factor in patient comorbidities, imaging uncertainty, and clinical judgment. MRI may be helpful.
- **SLICS ≥ 5**: Operative management is strongly recommended. These injuries are unstable and warrant surgical stabilization to prevent neurologic deterioration and restore spinal alignment.

## References
- Vaccaro AR, Hulbert RJ, Patel AA, et al. The Subaxial Cervical Spine Injury Classification System: A Novel Approach to Recognize the Importance of Morphology, Neurology, and Integrity of the Disco-Ligamentous Complex. *Spine*. 2009;34(21):2365-2374.
- Vaccaro AR, Koerner JD, Radcliff KE, et al. AOSpine Subaxial Cervical Spine Injury Classification System. *Eur Spine J*. 2016;25(7):1991-1997.

## How to Run
bash
python "Subaxial Injury Classification and Severity Scale (SLICS)/scripts/main.py" --patient_id <PATIENT_ID>
