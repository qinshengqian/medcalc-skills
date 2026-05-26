---
name: El-Ganzouri Risk Index (EGRI) for Difficult Airway
description: Predicts risk of difficult airway/intubation using 7 multivariate predictors including mouth opening, thyromental distance, Mallampati class, neck movement, jaw protrusion, weight, and history of difficult intubation.
inputs:
  - name: mouth_opening_cm
    type: float
    description: Inter-incisor distance in centimeters
  - name: thyromental_distance_cm
    type: float
    description: Thyromental distance in centimeters
  - name: mallampati_class
    type: string
    description: Modified Mallampati Classification (I, II, III, or IV)
  - name: neck_movement_degrees
    type: float
    description: Total neck flexion plus extension range in degrees
  - name: ability_to_prognath
    type: boolean
    description: Whether the patient can advance their lower jaw forward past upper teeth
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: history_difficult_intubation
    type: string
    description: History of difficult intubation (None, Questionable, or Definite)
outputs:
  - name: egri_score
    type: integer
    description: El-Ganzouri Risk Index score ranging from 0 to 12
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, or High)
---

# El-Ganzouri Risk Index (EGRI) for Difficult Airway

## Description
The El-Ganzouri Risk Index (EGRI), also known as the Simplified Airway Risk Index (SARI), is a multivariate risk score that estimates the probability of difficult tracheal intubation. It integrates seven independent predictors of difficult airway into a single numerical score ranging from 0 to 12.

## Clinical Use Case
Use this calculator when assessing a patient's airway prior to intubation, especially in:
- Preoperative airway assessment
- ICU patients requiring urgent/emergent intubation
- Patients with multiple risk factors for difficult airway
- Planning airway management strategy (e.g., video laryngoscopy vs. direct laryngoscopy, awake intubation)

## Calculation Steps
The EGRI score is calculated by summing points across 7 predictors:

### 1. Mouth Opening
- ≥4 cm → 0 points
- <4 cm → 1 point

### 2. Thyromental Distance
- >6.5 cm → 0 points
- 6.0–6.5 cm → 1 point
- <6.0 cm → 2 points

### 3. Modified Mallampati Classification
- Class I (soft palate, fauces, uvula, pillars visible) → 0 points
- Class II (soft palate, fauces, uvula visible) → 1 point
- Class III (soft palate and base of uvula visible) → 2 points
- Class IV (soft palate not visible) → 2 points

### 4. Neck Movement
- >90° → 0 points
- 80–90° → 1 point
- <80° → 2 points

### 5. Ability to Prognath (Advance Lower Jaw)
- Yes → 0 points
- No → 1 point

### 6. Weight
- <90 kg → 0 points
- 90–110 kg → 1 point
- >110 kg → 2 points

### 7. History of Difficult Intubation
- None → 0 points
- Questionable → 1 point
- Definite → 2 points

**Total EGRI Score = Sum of all 7 component scores (range: 0–12)**

## Interpretation
- **0–3 points**: Low risk of difficult airway
- **4–7 points**: Intermediate risk of difficult airway
- **8–12 points**: High risk of difficult airway

### Clinical Recommendations
- **Low risk**: Standard airway management typically appropriate
- **Intermediate risk**: Consider video-assisted laryngoscopy; have backup airway equipment available
- **High risk**: Strongly consider video-assisted laryngoscopy, awake intubation, or advanced airway techniques; ensure difficult airway equipment is immediately available

## References
1. El-Ganzouri AR, McCarthy RJ, Tuman KJ, et al. Preoperative airway assessment: predictive value of a multivariate risk index. Anesth Analg. 1996;82(6):1197-1204.
2. Cortellazzi P, Minati L, Falcone C, et al. Predictive value of the El-Ganzouri multivariate risk index for difficult tracheal intubation: a comparison of Glidescope videolaryngoscopy and conventional Macintosh laryngoscopy. Br J Anaesth. 2007;99(6):906-911.
3. Caldiroli D, Cortellazzi P. A new difficult airway management algorithm based upon the El-Ganzouri Risk Index. Indian J Anaesth. 2011;55(Suppl 1):S62-S69.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
