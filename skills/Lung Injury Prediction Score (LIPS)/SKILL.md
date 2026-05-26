---
name: Lung Injury Prediction Score (LIPS)
description: Identifies patients at high risk for developing acute lung injury (ALI)/ARDS based on predisposing conditions, risk modifiers, and physiologic parameters.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: lips_score
    type: float
    description: Total LIPS score (range 0 to ~20+)
  - name: risk_category
    type: string
    description: Risk category (Low risk if score ≤4, High risk if score >4)
  - name: management_recommendation
    type: string
    description: Recommended management based on risk category
---

# Lung Injury Prediction Score (LIPS)

## Description
The Lung Injury Prediction Score (LIPS) is a validated clinical prediction tool that identifies patients at high risk for developing acute lung injury (ALI) or acute respiratory distress syndrome (ARDS). It was developed by Gajic et al. and incorporates predisposing conditions, surgical risk factors, trauma factors, and physiologic risk modifiers assessed at the time of hospital admission.

## Clinical Use Case
LIPS should be calculated early in a patient's hospital course (typically in the ED or upon ICU admission) to:
- Identify patients at high risk for ARDS before it fully develops
- Trigger early implementation of ARDS-prevention bundles
- Guide lung-protective ventilation strategies
- Inform prognosis and intensity of monitoring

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
|-------------|--------|
| Orthopedic spine | +1 |
| Acute abdomen | +2 |
| Cardiac | +2.5 |
| Aortic vascular | +3.5 |
| If emergency surgery | +1.5 |

### Step 3: High-Risk Trauma (select all that apply)
| Trauma Type | Points |
|------------|--------|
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

### Step 5: Sum all points for total LIPS score

## Interpretation
| Score | Risk | Management |
|-------|------|------------|
| ≤4 | Low risk | Continue standard management and routine monitoring |
| >4 | High risk | Implement ARDS-prevention bundle: lung-protective ventilation (≤6 mL/kg PBW, Pplat <30 cm H₂O), avoid high FiO₂ and driving pressures, conservative IV fluid strategy, minimize transfusions, treat underlying condition |

## References
1. Gajic O, et al. Lung Injury Prediction Score: Derivation and Validation. Am J Respir Crit Care Med. 2011
2. Trillo-Alvarez C, et al. Acute lung injury prediction score: derivation and validation in a population-based sample. Eur Respir J. 2011;37(3):604-609.
3. MDCalc: Lung Injury Prediction Score (LIPS). https://www.mdcalc.com/calc/10281/lung-injury-prediction-score-lips

## How to Run
bash
python Lung\ Injury\ Prediction\ Score\ \(LIPS\)/scripts/main.py --patient_id <PATIENT_ID>
