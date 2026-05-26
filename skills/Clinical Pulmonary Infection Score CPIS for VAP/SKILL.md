---
name: Clinical Pulmonary Infection Score (CPIS) for Ventilator-Associated Pneumonia (VAP)
description: Calculates CPIS to evaluate the likelihood of ventilator-associated pneumonia in intubated ICU patients based on temperature, WBC, tracheal secretions, oxygenation, radiographic findings, and microbiology data.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data
outputs:
  - name: cpis_score
    type: integer
    description: Total CPIS score (0-12)
  - name: risk_category
    type: string
    description: VAP likelihood category (Low <6, High ≥6)
---

# Clinical Pulmonary Infection Score (CPIS) for VAP

## Description
The Clinical Pulmonary Infection Score (CPIS) is a bedside tool used to diagnose ventilator-associated pneumonia (VAP) in intubated ICU patients. It integrates clinical, radiographic, and microbiological data into a composite score.

## Clinical Use Case
Used when an intubated ICU patient develops signs suspicious for VAP (fever, purulent secretions, worsening oxygenation, new infiltrate on CXR). Helps determine whether to initiate empiric antibiotics and whether to continue them based on clinical trajectory.

## Calculation Steps
The CPIS consists of 6 components, each scored 0-2:

1. **Temperature (°C)**
   - 0: 36.5–38.4
   - 1: 38.5–38.9
   - 2: ≤36 or ≥39

2. **White Blood Cell Count (×10³/µL)**
   - 0: 4–11
   - 1: 11–17
   - 2: <4 or ≥17 OR 11–17 with significant left shift (band forms ≥50% or band neutrophils absolute elevated)

3. **Tracheal Secretions**
   - 0: None/rare
   - 1: Non-purulent, present
   - 2: Purulent, present

4. **PaO₂/FiO₂ (mmHg)**
   - 0: ≥240 or ARDS
   - 1: 175–239
   - 2: ≤174

5. **Chest X-ray Infiltrates**
   - 0: No infiltrate
   - 1: Diffuse/patchy infiltrate
   - 2: Localized infiltrate (consolidation)

6. **Microbiology**
   - 0: No/pathogen not cultured
   - 1: Pathogen cultured in moderate growth
   - 2: Pathogen cultured in heavy growth OR same organism on Gram stain and culture

**Total CPIS = Sum of all 6 components (range 0–12)**

## Interpretation
- **CPIS < 6**: Low probability of VAP; consider withholding or discontinuing antibiotics
- **CPIS ≥ 6**: High probability of VAP; recommend initiating empiric antibiotic therapy
- **CPIS ≥ 6 at 72 hours**: Strong indication to continue targeted antibiotic therapy

## References
- Pugin J, et al. Diagnosis of ventilator-associated pneumonia by bacteriologic analysis of bronchoscopic and nonbronchoscopic "blind" bronchoalveolar lavage fluid. Am Rev Respir Dis. 1991.
- Singh N, et al. Short-course empiric antibiotic therapy for patients with pulmonary infiltrates in the intensive care unit. Am J Respir Crit Care Med. 2000.

## How to Run
bash
python Clinical Pulmonary Infection Score CPIS for VAP/scripts/main.py --patient_id <PATIENT_ID>
