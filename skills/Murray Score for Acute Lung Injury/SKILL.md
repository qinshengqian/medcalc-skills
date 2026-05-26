---
name: Murray Score for Acute Lung Injury
description: Quantifies severity of acute lung injury based on chest X-ray findings, P/F ratio, PEEP level, and respiratory system compliance
inputs:
  - name: cxr_quadrants
    type: integer
    description: Number of quadrants with alveolar consolidation on chest X-ray (0-4)
  - name: pf_ratio
    type: float
    description: PaO2/FiO2 ratio in mmHg
  - name: peep
    type: float
    description: Positive end-expiratory pressure in cmH2O
  - name: compliance
    type: float
    description: Respiratory system static compliance in mL/cmH2O
outputs:
  - name: cxr_score
    type: float
    description: Chest X-ray component score (0-4)
  - name: hypoxemia_score
    type: float
    description: Hypoxemia component score (0-4)
  - name: peep_score
    type: float
    description: PEEP component score (0-4)
  - name: compliance_score
    type: float
    description: Compliance component score (0-4)
  - name: total_score
    type: float
    description: Final Murray Score (sum of components / 4)
  - name: interpretation
    type: string
    description: Classification of lung injury severity
---

# Murray Score for Acute Lung Injury

## Description
The Murray Score (also known as the Lung Injury Score) quantifies the severity of acute lung injury by integrating four key components: extent of radiographic involvement, degree of hypoxemia, level of PEEP required, and respiratory system compliance. It provides a more comprehensive assessment of lung injury than the P/F ratio alone.

## Clinical Use Case
Used in the ICU to systematically evaluate the severity of lung injury in mechanically ventilated patients, particularly those with or at risk for ARDS. Helps guide ventilator strategy decisions and determine the need for rescue therapies such as prone positioning, inhaled pulmonary vasodilators, or ECMO.

## Calculation Steps

### Component 1: Chest X-Ray Score
Number of quadrants with alveolar consolidation:
- 0 = No alveolar consolidation
- 1 = 1 quadrant consolidated
- 2 = 2 quadrants consolidated
- 3 = 3 quadrants consolidated
- 4 = 4 quadrants consolidated

### Component 2: Hypoxemia Score (PaO2/FiO2)
- 0 = PaO2/FiO2 ≥ 300
- 1 = PaO2/FiO2 225–299
- 2 = PaO2/FiO2 175–224
- 3 = PaO2/FiO2 100–174
- 4 = PaO2/FiO2 < 100

### Component 3: PEEP Score
- 0 = PEEP ≤ 5 cmH2O
- 1 = PEEP 6–8 cmH2O
- 2 = PEEP 9–11 cmH2O
- 3 = PEEP 12–14 cmH2O
- 4 = PEEP ≥ 15 cmH2O

### Component 4: Compliance Score
Respiratory system compliance (mL/cmH2O):
- 0 = ≥ 80
- 1 = 60–79
- 2 = 40–59
- 3 = 20–39
- 4 = ≤ 19

### Final Score
Murray Score = (CXR Score + Hypoxemia Score + PEEP Score + Compliance Score) / 4

## Interpretation
- **0**: No lung injury
- **0.1–2.5**: Mild-to-moderate lung injury (consistent with ALI)
- **>2.5**: Severe lung injury (consistent with ARDS)

A score >2.5 in the context of an appropriate clinical trigger should prompt consideration of lung-protective ventilation strategies, prone positioning, and potential escalation to rescue therapies.

## References
- Murray JF, Matthay MA, Luce JM, Flick MR. An expanded definition of the adult respiratory distress syndrome. Am Rev Respir Dis. 1988;138(3):720-723.
- Bernard GR, Artigas A, Brigham KL, et al. The American-European Consensus Conference on ARDS. Am J Respir Crit Care Med. 1994;149(3):818-824.

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>

The script will query the EHR database for the patient's chest X-ray findings, blood gas values (PaO2, FiO2), ventilator settings (PEEP, tidal volume, peak inspiratory pressure), and calculate the Murray Score automatically.

### Command-Line Overrides

If the EHR data is incomplete or outdated (e.g., NIV PEEP instead of current invasive ventilation PEEP), use these optional overrides:


python scripts/main.py --patient_id <PATIENT_ID> \
  --peep 14 \
  --compliance 23 \
  --pao2 70 \
  --fio2 0.90 \
  --cxr_quadrants 3


Available overrides:
- `--pao2`: PaO2 in mmHg
- `--fio2`: FiO2 as fraction (0.21-1.0) or percentage (21-100)
- `--peep`: PEEP in cmH2O
- `--compliance`: Static compliance in mL/cmH2O
- `--tidal_volume`: Tidal volume in mL
- `--peak_pressure`: Peak inspiratory pressure in cmH2O
- `--plateau_pressure`: Plateau pressure in cmH2O
- `--cxr_quadrants`: Number of quadrants with consolidation on CXR (0-4)

### PEEP Priority Logic

When both NIV and invasive ventilation orders exist, the script prioritizes PEEP from the invasive ventilation order over the NIV order, as the patient's current ventilator settings should reflect the most recent mode of support.