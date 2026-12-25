---
name: Spinal Instability Neoplastic Scale (SINS) Score
description: Assesses mechanical stability of spine in patients with metastatic spinal disease
inputs:
  - name: location
    type: string
    description: Spinal region of the lesion (junctional, mobile, semi-rigid, rigid)
  - name: pain_type
    type: string
    description: Type of pain - mechanical, biological, or pain-free
  - name: bone_lesion
    type: string
    description: Radiographic bone lesion character (lytic, mixed, sclerotic)
  - name: alignment
    type: string
    description: Radiographic spinal alignment (subluxation, kyphotic_deformity, normal)
  - name: vertebral_collapse
    type: string
    description: Degree of vertebral body collapse (>50%_collapse, <50%_collapse, no_collapse_>50%_body, none)
  - name: posterolateral_involvement
    type: string
    description: Posterolateral element involvement (bilateral, unilateral, none)
outputs:
  - name: sins_score
    type: integer
    description: Total SINS score (0-18)
  - name: stability_category
    type: string
    description: Stability classification (stable, potentially_unstable, unstable)
---

# Spinal Instability Neoplastic Scale (SINS) Score

## Description
The SINS Score is a validated tool developed by the Spine Oncology Study Group to systematically assess the mechanical stability of the spine in patients with neoplastic spinal disease. It helps identify patients who may benefit from surgical stabilization versus those who can be managed conservatively.

## Clinical Use Case
Used in patients with spinal metastases to determine mechanical stability and guide decisions about surgical consultation, bracing, radiation, or conservative management.

## Calculation Steps

### 1. Location (0-3 points)
- Junctional spine (occiput-C2, C7-T2, T11-L1, L5-S1): **3**
- Mobile spine (C3-C6, L2-L4): **2**
- Semi-rigid spine (T3-T10): **1**
- Rigid spine (S2-S5): **0**

### 2. Pain (0-3 points)
- Mechanical pain (worse with loading/movement, better at rest): **3**
- Biological pain (non-mechanical, night pain): **1**
- Pain-free: **0**

### 3. Bone lesion (0-2 points)
- Lytic: **2**
- Mixed (lytic and sclerotic): **1**
- Sclerotic: **0**

### 4. Radiographic spinal alignment (0-4 points)
- Subluxation/translation present: **4**
- De novo kyphotic deformity: **2**
- Normal alignment: **0**

### 5. Vertebral body collapse (0-3 points)
- >50% collapse: **3**
- <50% collapse: **2**
- No collapse with >50% vertebral body involved: **1**
- None of the above: **0**

### 6. Posterolateral involvement (0-3 points)
- Bilateral: **3**
- Unilateral: **1**
- None: **0**

### Total Score
Sum of all components (range 0-18)

## Interpretation
- **0-6**: Stable — Conservative management generally appropriate
- **7-12**: Potentially unstable (indeterminate) — Surgical consultation recommended; consider bracing and close follow-up
- **13-18**: Unstable — Surgical stabilization strongly recommended if patient is a surgical candidate

## References
- Fourney DR, et al. A new classification system for spinal instability in neoplastic disease: an evidence-based approach and expert consensus from the Spine Oncology Study Group. Spine. 2011;36(22):E1491-E1497.
- Fisher CG, et al. A novel classification system for spinal instability in neoplastic disease: an evidence-based approach and expert consensus from the Spine Oncology Study Group. Spine. 2010;35(22):E1221-E1229.

## How to Run

python "Spinal Instability Neoplastic Scale (SINS) Score/scripts/main.py" --patient_id <PATIENT_ID>
