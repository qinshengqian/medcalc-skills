---
name: Solitary Pulmonary Nodule (SPN) Malignancy Risk Score (Mayo Clinic Model)
description: Estimates the probability of malignancy in a solitary pulmonary nodule based on clinical and radiographic features
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: smoking
    type: boolean
    description: Whether the patient is a current or former smoker
  - name: extrathoracic_cancer_history
    type: boolean
    description: History of extrathoracic malignancy diagnosed more than 5 years ago
  - name: nodule_diameter_mm
    type: float
    description: Diameter of the solitary pulmonary nodule in millimeters
  - name: spiculation
    type: boolean
    description: Whether the nodule has spiculated margins on CT
  - name: upper_lobe_location
    type: boolean
    description: Whether the nodule is located in an upper lobe
outputs:
  - name: probability_malignancy
    type: float
    description: Estimated probability of malignancy (0-1)
  - name: risk_category
    type: string
    description: Risk category (Low <5%, Intermediate 5-65%, High >65%)
---

# Solitary Pulmonary Nodule (SPN) Malignancy Risk Score (Mayo Clinic Model)

## Description
The Mayo Clinic Model estimates the probability that a solitary pulmonary nodule is malignant based on 6 independent predictors identified through logistic regression analysis.

## Clinical Use Case
This calculator is used when a solitary pulmonary nodule is identified on chest imaging (CT or radiograph) to help determine the likelihood of malignancy and guide further diagnostic workup (e.g., surveillance CT, PET scan, or tissue biopsy).

## Calculation Steps
The logistic regression model computes:

**x = -6.8272 + (0.0391 × age) + (0.7917 × smoking) + (1.3388 × cancer_history) + (0.1274 × nodule_diameter_mm) + (1.0407 × spiculation) + (0.7838 × upper_lobe)**

Where each binary variable is 1 if present, 0 if absent.

**Probability = e^x / (1 + e^x)**

### Variable Definitions:
| Variable | Type | Values |
|----------|------|--------|
| Age | Continuous | Years |
| Smoking | Binary | 1 = current or former smoker, 0 = never smoker |
| Extrathoracic cancer history | Binary | 1 = history of extrathoracic malignancy >5 years ago, 0 = no such history |
| Nodule diameter | Continuous | Millimeters |
| Spiculation | Binary | 1 = spiculated margins on CT, 0 = no spiculation |
| Upper lobe location | Binary | 1 = upper lobe, 0 = other location |

## Interpretation
- **Low risk (<5%)**: Surveillance CT follow-up may be appropriate
- **Intermediate risk (5-65%)**: Further workup with PET scan or CT follow-up
- **High risk (>65%)**: Tissue diagnosis (biopsy) or surgical resection should be strongly considered

## References
Swensen SJ, et al. The probability of malignancy in solitary pulmonary nodules. Arch Intern Med. 1997;157(8):849-855.

## How to Run

python "Solitary Pulmonary Nodule SPN Malignancy Risk Score Mayo Clinic Model/scripts/main.py" --patient_id <PATIENT_ID>

