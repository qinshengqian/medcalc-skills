---
name: Neutrophil-Lymphocyte Ratio (NLR) Calculator
description: Calculates the Neutrophil-Lymphocyte Ratio (NLR) from absolute neutrophil count and absolute lymphocyte count, used as an inflammatory biomarker in various clinical settings including neonatal sepsis assessment.
inputs:
  - name: absolute_neutrophil_count
    type: float
    description: Absolute neutrophil count in x10^3/uL
  - name: absolute_lymphocyte_count
    type: float
    description: Absolute lymphocyte count in x10^3/uL
outputs:
  - name: nlr
    type: float
    description: Neutrophil-to-Lymphocyte Ratio (unitless)
---

# Neutrophil-Lymphocyte Ratio (NLR) Calculator

## Description
The Neutrophil-Lymphocyte Ratio (NLR) is a simple, readily available biomarker calculated from the absolute neutrophil count divided by the absolute lymphocyte count. It reflects the balance between innate (neutrophil-mediated) and adaptive (lymphocyte-mediated) immune responses, serving as an indicator of systemic inflammation.

## Clinical Use Case
NLR is used across multiple clinical contexts:
- **Neonatal sepsis**: Elevated NLR can support the diagnosis of early-onset neonatal sepsis and help risk-stratify well-appearing infants with risk factors
- **Adult sepsis**: NLR aids in diagnosing and predicting mortality in septic patients
- **Oncology**: Prognostic marker in various cancers
- **Cardiovascular disease**: Predictor of adverse outcomes in ACS, heart failure
- **Inflammatory conditions**: IBD, rheumatoid arthritis, etc.

In the neonatal early-onset sepsis context, an elevated NLR in a well-appearing infant with maternal risk factors (prolonged rupture of membranes, intrapartum fever, inadequate GBS prophylaxis) may lower the threshold for escalating to formal sepsis criteria assessment and empiric antibiotic therapy.

## Calculation Steps
1. Obtain the Absolute Neutrophil Count (ANC) in x10^3/uL from CBC with differential
2. Obtain the Absolute Lymphocyte Count (ALC) in x10^3/uL from CBC with differential
3. Calculate NLR = ANC / ALC

## Interpretation
### General Reference Ranges (Adults)
| NLR Value | Interpretation |
|-----------|---------------|
| < 2.0     | Normal / Low inflammatory state |
| 2.0 - 3.0 | Mild elevation, borderline inflammation |
| 3.0 - 5.0 | Moderate elevation, significant inflammation |
| > 5.0     | Severe elevation, strong inflammatory response |

### Neonatal-Specific Considerations
- Normal neonatal NLR values are generally higher than adult values due to physiological neutrophilia in the immediate newborn period
- In term neonates, NLR values typically range from 1.5 to 5.0 in the first 24-72 hours of life
- An NLR > 5.0 in a neonate with risk factors for sepsis should raise concern for significant inflammatory response
- An NLR between 3.0-5.0 in a neonate should be interpreted in the context of clinical presentation and risk factors
- Low NLR (< 1.0) may indicate lymphocyte-predominant response or neutropenia, which can also be concerning in neonates

### Integration with Sepsis Risk Assessment
- In well-appearing neonates with maternal risk factors, an elevated NLR supports the decision to initiate empiric antibiotics
- A normal NLR does not exclude sepsis and should not be used alone to withhold treatment when clinical or risk factor assessment warrants it
- NLR should be used as part of a multimodal assessment including clinical exam, other CBC parameters (I:T ratio, WBC trend), and risk calculators

## References
1. Zahorec R. Ratio of neutrophil to lymphocyte counts—rapid and simple parameter of systemic inflammation in critically ill. Bratisl Lek Listy. 2001;102(1):5-14.
2. Celik E, et al. Neutrophil-to-lymphocyte ratio as a marker of neonatal sepsis. J Matern Fetal Neonatal Med.. 2021.
3. Omer A, et al. Neutrophil/lymphocyte ratio in neonatal sepsis: a diagnostic marker. Pediatr Int. 2022.

## How to Run
bash
python "Neutrophil-Lymphocyte Ratio NLR Calculator/scripts/main.py" --patient_id <PATIENT_ID>
