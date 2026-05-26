---
name: Pediatric Asthma Score (PAS)
description: Stratifies asthma exacerbation severity in children aged 2 years and older based on respiratory rate, oxygen requirements, auscultation, retractions, and dyspnea.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: pediatric_asthma_score
    type: integer
    description: Total Pediatric Asthma Score for the primary assessment (range 5-15)
  - name: severity
    type: string
    description: Severity classification (Mild/Moderate/Severe)
  - name: recommendation
    type: string
    description: Clinical management recommendation based on severity
  - name: initial_assessment
    type: object
    description: Initial (pre-treatment) PAS with component scores
  - name: post_treatment_assessment
    type: object
    description: Post-treatment PAS with component scores
  - name: score_change
    type: integer
    description: Change in PAS from initial to post-treatment (negative = improvement)
---

# Pediatric Asthma Score (PAS)

## Description
The Pediatric Asthma Score (PAS) is a validated clinical tool that stratifies the severity of asthma exacerbations in children aged 2 years and older. It uses five clinical parameters to assign a score from 5 to 15, which then classifies the exacerbation as mild, moderate, or severe.

## Clinical Use Case
The PAS is used in emergency department and inpatient settings to:
- Objectively assess the severity of pediatric asthma exacerbations
- Guide treatment decisions and therapy-driven protocols
- Monitor response to treatment through serial assessments
- Determine disposition (discharge vs. admission vs. escalation)

**Contraindications:** Do not use in patients under 2 years of age, in severe distress requiring emergent intervention, or with a clear alternative diagnosis.

## Calculation Steps
The PAS evaluates five clinical parameters, each scored 1-3:

### 1. Respiratory Rate (age-adjusted)
| Age Group | Score 1 | Score 2 | Score 3 |
|-----------|---------|---------|---------|
| <2 years | <30 | 30-50 | >50 |
| 2-5 years | <25 | 25-40 | >40 |
| ≥6 years | <20 | 20-30 | >30 |

### 2. Oxygen Requirements
| Score | Criteria |
|-------|----------|
| 1 | >95% on room air |
| 2 | 90-95% on room air |
| 3 | <90% on room air or any supplemental oxygen |

### 3. Auscultation
| Score | Criteria |
|-------|----------|
| 1 | Normal breath sounds to end-expiratory wheeze only |
| 2 | Expiratory wheezing |
| 3 | Inspiratory and expiratory wheezing to diminished breath sounds |

### 4. Retractions
| Score | Criteria |
|-------|----------|
| 1 | None or intercostal only |
| 2 | Intercostal and substernal |
| 3 | Intercostal, substernal, and supraclavicular |

### 5. Dyspnea (Speech)
| Score | Criteria |
|-------|----------|
| 1 | Speaks in sentences (or coos and babbles) |
| 2 | Speaks partial sentences (or short cry) |
| 3 | Speaks in single words or short phrases (or grunts) |

### Total Score = Sum of all 5 parameters (range: 5-15)

## Interpretation
| Score Range | Severity | Management |
|-------------|----------|------------|
| 5-7 | Mild | Consider de-escalation of therapy, spacing of albuterol, interval assessments, or preparation for discharge |
| 8-11 | Moderate | Continue current treatment and interval assessment |
| 12-15 | Severe | Consider escalation of treatment, increasing nebulizer frequency, adding controller medications (ipratropium bromide, terbutaline), transfer to monitored unit |

## How to Run
bash
python "Pediatric Asthma Score (PAS)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Pediatric Asthma Score (PAS)/scripts/main.py" --patient_id P000885_67061e05


## References
- Kelly CS, Anderson CL, Brown PA, et al. Pediatric Asthma Score. Validated for use in children ≥2 years.
- MDCalc: https://www.mdcalc.com/calc/3935/pediatric-asthma-score-pas
- NHLBI Guidelines for the Diagnosis and Management of Asthma
- Therapy-driven protocol derived from review of asthma practice patterns and NHLBI guidelines.