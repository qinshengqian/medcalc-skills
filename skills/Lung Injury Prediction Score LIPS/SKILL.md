---
name: Lung Injury Prediction Score (LIPS)
description: Identifies patients at high risk for developing acute lung injury (ALI) / ARDS based on predisposing conditions, high-risk surgery/trauma, and risk modifiers.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: lips_score
    type: float
    description: Total LIPS score (sum of all applicable point values)
  - name: risk_level
    type: string
    description: Risk classification (Low risk if score ≤4, High risk if score >4)
  - name: management
    type: string
    description: Recommended management based on risk level
---

# Lung Injury Prediction Score (LIPS)

## Description
The Lung Injury Prediction Score (LIPS) is a validated clinical prediction tool that identifies patients at high risk for developing acute lung injury (ALI) at the time of hospital admission. It combines predisposing conditions, high-risk surgical/trauma factors, and risk modifiers into a single numerical score.

## Clinical Use Case
Use LIPS early in the course of hospitalized patients (particularly in the ED or upon ICU admission) who have risk factors for ARDS. A score >4 indicates high risk for developing ALI/ARDS and warrants implementation of an ARDS-prevention bundle.

## Calculation Steps

### Step 1: Predisposing Conditions (select all that apply)
| Condition | Points |
|-----------|--------|
| Shock | +2 |
| Aspiration | +2 |
| Sepsis | +1 |
| Pneumonia | +1.5 |

### Step 2: High-Risk Surgery (select all that apply)
| Surgery Type | Points |
|--------------|--------|
| Orthopedic spine | +1 |
| Acute abdomen | +2 |
| Cardiac | +2.5 |
| Aortic vascular | +3.5 |
| If emergency surgery | +1.5 |

### Step 3: High-Risk Trauma (select all that apply)
| Trauma Type | Points |
|-------------|--------|
| Traumatic brain injury | +2 |
| Smoke inhalation | +2 |
| Near drowning | +2 |
| Lung contusion | +1.5 |
| Multiple fractures | +1.5 |

### Step 4: Risk Modifiers (select all that apply)
| Modifier | Points |
|----------|--------|
| Alcohol abuse | +1 |
| Obesity (BMI >30) | +1 |
| Hypoalbuminemia | +1 |
| Chemotherapy | +1 |
| FiO2 >0.35 (>4 L/min) | +2 |
| Tachypnea (RR >30) | +1.5 |
| SpO2 <95% | +1 |
| Acidosis (pH <7.35) | +1.5 |
| Diabetes mellitus (only if sepsis) | -1 |

### Step 5: Sum all points to get the total LIPS score.

## Interpretation
- **Score ≤4:** Low risk — Continue standard management and routine monitoring.
- **Score >4:** High risk — Implement an ARDS-prevention bundle:
  - Close SpO₂ and work of breathing monitoring
  - Lung-protective ventilation (≤6 mL/kg PBW, Pplat <30 cm H₂O)
  - Avoid high FiO₂ and high driving pressures
  - Conservative IV fluid strategy with early diuresis once shock resolves
  - Restrictive transfusion thresholds
  - Treat underlying sepsis/pneumonia with appropriate antibiotics

## References
- Trillo-Alvarez C, et al. Acute lung injury prediction score: derivation and validation in a multicenter cohort. Eur Respir J. 2011;37(3):604-610.
- Gajic O, et al. Lung Injury Prediction Score (LIPS). MDCalc. https://www.mdcalc.com/calc/10281/lung-injury-prediction-score-lips

## How to Run
bash
python "Lung Injury Prediction Score LIPS/scripts/main.py" --patient_id <PATIENT_ID>
