---
name: ACR/EULAR 2010 Rheumatoid Arthritis Classification Criteria
description: Classifies rheumatoid arthritis based on joint involvement, serology, acute-phase reactants, and symptom duration. A score ≥6 classifies as RA.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total ACR/EULAR 2010 score (0-10)
  - name: classification
    type: string
    description: Whether the patient meets RA classification criteria (score ≥6 = RA)
  - name: joint_involvement_score
    type: integer
    description: Points from joint involvement domain (0-5)
  - name: serology_score
    type: integer
    description: Points from serology domain (0-3)
  - name: acute_phase_reactant_score
    type: integer
    description: Points from acute-phase reactants domain (0-1)
  - name: duration_score
    type: integer
    description: Points from symptom duration domain (0-1)
---

# ACR/EULAR 2010 Rheumatoid Arthritis Classification Criteria

## Description
The 2010 ACR/EULAR classification criteria for rheumatoid arthritis (RA) provide a scoring system to classify patients as having RA based on four domains: joint involvement, serology, acute-phase reactants, and symptom duration. A total score of ≥6 (out of 10) classifies the patient as having RA.

## Clinical Use Case
Used to classify patients with synovitis (swelling or tenderness) not better explained by another disease. Essential for differentiating RA from other inflammatory arthritides, including SLE-related arthritis. Patients must have at least one joint with definite clinical synovitis and the synovitis must not be better explained by another disease.

## Calculation Steps

### Domain A: Joint Involvement (0-5 points)
| Joint Distribution | Points |
|---|---|
| 1 large joint | 0 |
| 2-10 large joints | 1 |
| 1-3 small joints (± large joints) | 2 |
| 4-10 small joints (± large joints) | 3 |
| >10 joints (at least 1 small joint) | 5 |

Small joints: MCPs, PIPs, MTPs (2-5), wrists, IP of thumb. Large joints: shoulders, elbows, hips, knees, ankles.

### Domain B: Serology (0-3 points)
| Serologic Finding | Points |
|---|---|
| Negative RF AND negative anti-CCP | 0 |
| Low-positive RF OR low-positive anti-CCP | 2 |
| High-positive RF OR high-positive anti-CCP | 3 |

Score the highest result (RF or anti-CCP). Low-positive = ≤3× ULN; High-positive = >3× ULN.

### Domain C: Acute-Phase Reactants (0-1 point)
| Finding | Points |
|---|---|
| Normal CRP AND normal ESR | 0 |
| Abnormal CRP OR abnormal ESR | 1 |

### Domain D: Symptom Duration (0-1 point)
| Duration | Points |
|---|---|
| <6 weeks | 0 |
| ≥6 weeks | 1 |

### Total Score
Sum of all domains (0-10). Score ≥6 = RA classification.

## Interpretation
- **Score ≥6**: Patient can be classified as having rheumatoid arthritis
- **Score <6**: Does not meet classification criteria for RA (may need reassessment over time)

## References
- Aletaha D, et al. 2010 Rheumatoid arthritis classification criteria: an American College of Rheumatology/European League Against Rheumatism collaborative initiative. Ann Rheum Dis. 2010;69(9):1580-1588.

## How to Run
bash
python "ACR-EULAR 2010 Rheumatoid Arthritis Classification Criteria/scripts/main.py" --patient_id <PATIENT_ID>
