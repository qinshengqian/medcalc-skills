---
name: Modified Hoehn and Yahr Scale for Parkinson's Disease
description: Stages disease severity in Parkinson's disease from 0 (no signs) to 5 (bedridden), with half-point increments for transitional stages.
inputs:
  - name: bilateral_involvement
    type: boolean
    description: Whether the patient has bilateral motor involvement (bradykinesia, rigidity, or tremor on both sides)
  - name: axial_involvement
    type: boolean
    description: Whether the patient has axial involvement (posture, gait, or trunk involvement) without bilateral limb involvement
  - name: postural_instability
    type: boolean
    description: Whether the patient demonstrates postural instability on retropulsion/pull test (requires more than 1 corrective step or needs examiner support to avoid falling)
  - name: recovers_unaided_pull_test
    type: boolean
    description: Whether the patient recovers unaided on the pull/retropulsion test (takes corrective steps but does NOT need to be caught by the examiner; suggests Stage 2.5 rather than 3)
  - name: physically_independent
    type: boolean
    description: Whether the patient is physically independent (can walk and stand without assistance from another person; may use assistive devices)
  - name: severe_disability
    type: boolean
    description: Whether the patient has severe disability, still able to walk or stand unassisted but largely dependent for ADLs
  - name: wheelchair_or_bedridden
    type: boolean
    description: Whether the patient is confined to wheelchair or bedridden unless assisted
outputs:
  - name: hoehn_yahr_stage
    type: float
    description: Modified Hoehn and Yahr stage (0, 1, 1.5, 2, 2.5, 3, 4, or 5)
  - name: stage_description
    type: string
    description: Text description of the stage
---

# Modified Hoehn and Yahr Scale for Parkinson's Disease

## Description
The Modified Hoehn and Yahr Scale is a clinical staging system used to classify the severity of Parkinson's disease. It ranges from Stage 0 (no signs of disease) to Stage 5 (wheelchair bound or bedridden), with half-point increments for transitional stages (1.5, 2.5).

## Clinical Use Case
This scale is used during neurological assessment of Parkinson's disease patients to:
- Track disease progression over time
- Guide treatment decisions
- Communicate disease severity among clinicians
- Stratify patients for clinical trials

## Calculation Steps

### Modified Hoehn and Yahr Stages:

| Stage | Description |
|-------|-------------|
| 0 | No signs of disease |
| 1 | Unilateral disease only |
| 1.5 | Unilateral and axial involvement |
| 2 | Bilateral disease without impairment of balance |
| 2.5 | Mild bilateral disease with recovery on pull test |
| 3 | Mild to moderate bilateral disease; some postural instability; physically independent |
| 4 | Severe disability; still able to walk or stand unassisted |
| 5 | Wheelchair bound or bedridden unless assisted |

### Decision Logic:
1. If no signs of Parkinson's disease → Stage 0
2. If unilateral symptoms only (one side affected) → Stage 1
3. If unilateral symptoms plus axial involvement → Stage 1.5
4. If bilateral symptoms without any balance impairment → Stage 2
5. If bilateral with postural instability but recovers UNAIDED on pull test (takes corrective steps but does NOT need to be caught by examiner) → Stage 2.5
6. If bilateral with postural instability (would fall if not caught by examiner) but physically independent → Stage 3
7. If severe disability but still able to walk or stand unassisted → Stage 4
8. If wheelchair bound or bedridden unless assisted → Stage 5

### Key Distinctions:
- **Stage 2 vs 2.5**: In Stage 2, there is no balance impairment at all. In Stage 2.5, the pull test shows postural instability but the patient recovers unaided (takes corrective steps but does NOT need to be caught by the examiner).
- **Stage 2.5 vs 3**: In Stage 2.5, the patient recovers unaided on pull test (takes corrective steps but catches themselves without examiner support). In Stage 3, there is clear postural instability—the patient would fall if not caught by the examiner, but remains physically independent.
- **Stage 3 vs 4**: In Stage 3, the patient is physically independent. In Stage 4, the patient has severe disability and requires substantial help with ADLs but can still walk/stand unassisted.

## Interpretation
- **Stages 1-2**: Early disease, typically manageable with medication
- **Stage 2.5**: Transitional stage indicating emerging balance issues
- **Stage 3**: Milestone stage indicating postural instability; increased fall risk; may benefit from physical therapy and fall prevention strategies
- **Stages 4-5**: Advanced disease with significant functional impairment

## References
1. Hoehn MM, Yahr MD. Parkinsonism: onset, progression and mortality. Neurology. 1967;17(5):427-442.
2. Goetz CG, et al. Movement Disorder Society-sponsored revision of the Unified Parkinson's Disease Rating Scale (MDS-UPDRS). Movement Disorders. 2008;23(15):2129-2170.

## How to Run

python "Modified Hoehn and Yahr Scale for Parkinson's Disease/scripts/main.py" --patient_id <PATIENT_ID>
