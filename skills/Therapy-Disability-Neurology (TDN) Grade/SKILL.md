---
name: Therapy-Disability-Neurology (TDN) Grade
description: Classifies severity of adverse events after neurosurgery based on therapy required, disability level, and neurological deficits.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: therapy_level
    type: integer
    description: Therapy component score (0-4)
  - name: disability_level
    type: integer
    description: Disability component score (0-4)
  - name: neurology_level
    type: integer
    description: Neurology component score (0-4)
  - name: tdn_score
    type: integer
    description: Total TDN score (sum of components, max 5)
  - name: tdn_grade
    type: integer
    description: Final TDN Grade (same as total score)
---

# Therapy-Disability-Neurology (TDN) Grade

## Description
The Therapy-Disability-Neurology (TDN) Grade is a novel grading system that classifies the severity of adverse events (AEs) after neurosurgical procedures. Unlike previous classification systems, the TDN Grade integrates three patient-centered dimensions: the type of therapy required to manage the adverse event, the resulting disability, and the associated neurological deficits.

## Clinical Use Case
The TDN Grade is used to systematically classify post-neurosurgical complications in a way that captures their full impact on the patient. It is particularly useful for:
- Standardized reporting of adverse events in neurosurgery
- Guiding post-procedural surveillance intensity
- Determining rehabilitation and support needs
- Informing therapy adjustments
- Quality improvement and outcome benchmarking

## Calculation Steps

### Step 1: Assess Therapy Level (T)
| Level | Description |
|-------|-------------|
| 0 | Not requiring any treatment other than allowed modalities (antiemetics, antipyretics, analgesics, diuretics, electrolytes, bedside wound care) |
| 1 | Requiring pharmacological treatment, blood transfusion, or total parenteral nutrition |
| 2 | Requiring surgical, endoscopic, or radiologic intervention |
| 3 | Life-threatening, requiring management in intensive care |
| 4 | Resulting in death |

### Step 2: Assess Disability Level (D)
| Level | Description |
|-------|-------------|
| 0 | No disability |
| 1 | Minor disability (e.g., requires minor assistance with ADLs) |
| 2 | Moderate disability (e.g., requires significant assistance with ADLs) |
| 3 | Severe disability (e.g., fully dependent for ADLs) |
| 4 | Death |

### Step 3: Assess Neurology Level (N)
| Level | Description |
|-------|-------------|
| 0 | No new neurological deficit attributable to the adverse event |
| 1 | Minor neurological deficit (e.g., mild sensory change, slight weakness) |
| 2 | Moderate neurological deficit (e.g., cranial nerve palsy, hemiparesis) |
| 3 | Severe neurological deficit (e.g., coma, paraplegia) |
| 4 | Death due to neurological cause |

### Step 4: Calculate Total TDN Score
TDN Score = T + D + N (capped at maximum of 5)

The overall TDN Grade equals the total TDN Score.

## Interpretation
| TDN Grade | Severity | Description |
|-----------|----------|-------------|
| 0 | None | No adverse event or only observation needed |
| 1 | Mild | Minimal intervention; no significant disability or deficit |
| 2 | Moderate | Pharmacological treatment and/or minor disability/deficit |
| 3 | Significant | Intervention beyond pharmacotherapy and/or moderate disability/deficit |
| 4 | Severe | ICU-level care and/or severe disability/deficit |
| 5 | Critical | Maximum severity; life-threatening with severe outcomes or death |

## How to Run
bash
python "Therapy-Disability-Neurology (TDN) Grade/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Terrapon APR, Neidert MC, et al. Adverse Events in Neurosurgery: The Novel Therapy-Disability-Neurology (TDN) Grade. Neurosurgery. 2021;89(2):234-243.
- Terrapon APR, et al. Validation of the Therapy-Disability-Neurology (TDN) Grade using an international survey-based assessment. 2025.