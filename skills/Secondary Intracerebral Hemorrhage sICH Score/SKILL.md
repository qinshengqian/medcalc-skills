---
name: Secondary Intracerebral Hemorrhage (sICH) Score
description: Quantifies likelihood of underlying vascular etiology in patients with intracerebral hemorrhage (ICH)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: sich_score
    type: integer
    description: Total sICH Score (0-4+)
  - name: probability
    type: string
    description: Likelihood of underlying vascular cause
  - name: applicability
    type: string
    description: Whether the score is applicable (patient must have ICH)
---

# Secondary Intracerebral Hemorrhage (sICH) Score

## Description
The sICH Score quantifies the likelihood of an underlying vascular etiology (e.g., AVM, aneurysm, moyamoya, cerebral venous thrombosis) in patients presenting with intracerebral hemorrhage. It helps guide decisions about whether to pursue further vascular imaging (CTA, MRA, or catheter angiography).

## Clinical Use Case
Use in patients with spontaneous (non-traumatic) intracerebral hemorrhage to assess the probability of an underlying vascular cause and guide the need for additional vascular imaging.

**This score is NOT applicable to patients with ischemic stroke who do not have ICH.**

## Calculation Steps

### Step 1: Verify Applicability
- The patient must have intracerebral hemorrhage confirmed on imaging (NCCT)
- If no ICH is present, the score is not applicable

### Step 2: Score Components

| Component | Criteria | Points |
|-----------|----------|--------|
| **NCCT Probability of Vascular Cause** | Low | 0 |
| | Indeterminate | +1 |
| | High | +2 |
| **Age** | >71 years | 0 |
| | 46-70 years | +1 |
| | 18-45 years | +2 |
| **Sex** | Male | 0 |
| | Female | +1 |
| **Absence of both hypertension AND impaired coagulation** | No (i.e., has HTN or impaired coagulation) | 0 |
| | Yes (i.e., neither HTN nor impaired coagulation) | +1 |

### Step 3: NCCT Probability Assessment
- **Low probability**: Lobar or deep hemorrhage in a patient with hypertension and/or impaired coagulation, with no concerning imaging features
- **Indeterminate**: Mixed features
- **High probability**: Any of: lobar hemorrhage without hypertension/coagulopathy, irregular shape, satellite blebs, intraventricular extension, atypical location

### Impaired Coagulation Definition
- INR >3, or
- aPTT >80 sec, or
- Platelet count <50,000, or
- Daily antiplatelet therapy

## Interpretation

| Score | Probability of Vascular Cause on CTA |
|-------|--------------------------------------|
| 0 | ~0% |
| 1 | Low |
| 2 | Intermediate |
| ≥3 | High |

- sICH Score <2 with negative CTA: catheter angiogram generally NOT recommended (low yield)
- sICH Score ≥3 with negative CTA: catheter angiogram MAY be considered

## References
- Almandoz JD, et al. The Secondary Intracerebral Hemorrhage Score. AJNR. 2010;31(9):1653-1655.
- van Asch CJJ, et al. External Validation of the Secondary Intracerebral Hemorrhage Score. Stroke. 2013;44:2905-2909.

## How to Run
bash
python "Secondary Intracerebral Hemorrhage sICH Score/scripts/main.py" --patient_id <PATIENT_ID>

