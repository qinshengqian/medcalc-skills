---
name: SMART-COP Score for Pneumonia Severity
description: Predicts need for intensive respiratory or vasopressor support (IRVS) in community-acquired pneumonia (CAP)
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: smart_cop_score
    type: integer
    description: Total SMART-COP score (0-10)
  - name: risk_category
    type: string
    description: Risk category for needing IRVS (Low, Moderate, High, Very High)
  - name: irvs_probability
    type: string
    description: Estimated probability of needing intensive respiratory or vasopressor support
---

# SMART-COP Score for Pneumonia Severity

## Description
The SMART-COP score is a clinical prediction rule designed to identify patients with community-acquired pneumonia (CAP) who are likely to require intensive respiratory or vasopressor support (IRVS). It was developed by Charles et al. (2008) and validated across multiple cohorts.

## Clinical Use Case
Use in patients ≥18 years with clinical and radiographic findings consistent with community-acquired pneumonia. Does not apply to patients with significant immunosuppression. Particularly useful for predicting the need for ICU-level interventions (mechanical ventilation, vasopressors) rather than just ICU admission.

## Calculation Steps
The SMART-COP acronym represents:

| Letter | Criterion | Points | Age-Specific Threshold |
|--------|-----------|--------|----------------------|
| **S** | Systolic BP <90 mmHg | 2 | Same for all ages |
| **M** | Multilobar infiltrates on CXR | 2 | Same for all ages |
| **A** | Albumin <3.5 g/dL | 1 | Same for all ages |
| **R** | Respiratory rate elevated | 1 | ≥30/min if age ≤50; ≥25/min if age >50 |
| **T** | Tachycardia (heart rate) | 1 | ≥125 bpm if age ≤50; ≥90 bpm if age >50 |
| **C** | Confusion (new onset) | 1 | Same for all ages |
| **O** | Oxygenation impaired (PaO2) | 1 | <70 mmHg if age ≤50; <60 mmHg if age >50 |
| **P** | Arterial pH <7.35 | 1 | Same for all ages |

**Total Score Range: 0-10 points**

## Interpretation

| Score | Risk Category | Probability of Needing IRVS |
|-------|--------------|---------------------------|
| 0-2 | Low | ~1 in 20 (5% or less) |
| 3-4 | Moderate | ~1 in 8 (12-13%) |
| 5-6 | High | ~1 in 3 (30-33%) |
| 7-10 | Very High | ~2 in 3 (60-66%) |

A SMART-COP score ≥5 indicates severe CAP warranting consideration of ICU admission and preparation for escalation of care.

## How to Run
bash
python "SMART-COP Score for Pneumonia Severity/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Charles PGP, et al. SMART-COP: a tool for predicting the need for intensive respiratory or vasopressor support in community-acquired pneumonia. Clin Infect Dis. 2008;47(3):375-384.
2. Memon RA, et al. The Use of the SMART-COP Score in Predicting Severity of Community-Acquired Pneumonia. PMC. 2022.