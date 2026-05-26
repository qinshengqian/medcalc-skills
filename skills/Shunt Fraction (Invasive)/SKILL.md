---
name: Shunt Fraction (Invasive)
description: Calculates the intrapulmonary shunt fraction (Qs/Qt) using invasive hemodynamic data from a pulmonary artery catheter and co-oximetry, quantifying the proportion of cardiac output bypassing gas exchange.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: shunt_fraction
    type: float
    description: The calculated shunt fraction as a percentage (Qs/Qt %)
  - name: PAO2
    type: float
    description: Alveolar PO2 in mmHg calculated from the alveolar gas equation
  - name: CcO2
    type: float
    description: Pulmonary end-capillary O2 content (mL/dL)
  - name: CaO2
    type: float
    description: Arterial O2 content (mL/dL)
  - name: CvO2
    type: float
    description: Mixed venous O2 content (mL/dL)
---

# Shunt Fraction (Invasive)

## Description
The invasive shunt fraction (Qs/Qt) quantifies the proportion of cardiac output that flows through the pulmonary circulation without participating in gas exchange (intrapulmonary shunt). It uses data from a pulmonary artery catheter with co-oximetry and arterial blood gas analysis to calculate oxygen contents from three compartments: pulmonary end-capillary, arterial, and mixed venous blood.

## Clinical Use Case
This calculator is used in ICU patients with pulmonary artery catheters who have ARDS or other causes of significant hypoxemia. It helps clinicians:
- Quantify the degree of intrapulmonary shunt
- Guide PEEP optimization strategies
- Assess readiness for spontaneous breathing trials
- Differentiate shunt physiology from V/Q mismatch

## Calculation Steps

1. **Calculate Alveolar PO2 (PAO2)** using the alveolar gas equation:
   PAO2 = FiO2 × (Patm - PH2O) - PaCO2 / RQ
   - Patm = 760 mmHg (sea level)
   - PH2O = 47 mmHg (water vapor pressure at 37°C)
   - RQ = 0.8 (respiratory quotient, assumed)

2. **Determine end-capillary O2 saturation (ScO2)**:
   - If measured pulmonary venous saturation is available, use that
   - Otherwise, estimate from PAO2 using the oxyhemoglobin dissociation curve
   - If PAO2 > 150 mmHg, ScO2 ≈ 100%

3. **Estimate mixed venous PO2 (PvO2)** from SvO2 using the Hill equation:
   PvO2 = P50 × (SvO2 / (100 - SvO2))^(1/n)
   - P50 = 26.6 mmHg
   - n = 2.7 (Hill coefficient)

4. **Calculate O2 contents**:
   - CcO2 = (Hb × 1.34 × ScO2/100) + (0.0031 × PAO2)
   - CaO2 = (Hb × 1.34 × SaO2/100) + (0.0031 × PaO2)
   - CvO2 = (Hb × 1.34 × SvO2/100) + (0.0031 × PvO2)

5. **Calculate Shunt Fraction**:
   Qs/Qt = (CcO2 - CaO2) / (CcO2 - CvO2) × 100%

## Interpretation
| Shunt Fraction | Interpretation |
|----------------|----------------|
| < 5% | Normal (physiological shunt) |
| 5–10% | Mild shunt; acceptable for SBT consideration |
| 10–20% | Moderate shunt; may require PEEP optimization before weaning |
| > 20% | Severe shunt; weaning likely unsafe; focus on treating underlying cause |

## References
- West JB. Respiratory Physiology: The Essentials. 10th ed.
- Marino PL. The ICU Book. 4th ed.
- CCPA/ATS Clinical Practice Guidelines for Mechanical Ventilation

## How to Run
bash
python "Shunt Fraction (Invasive)/scripts/main.py" --patient_id <PATIENT_ID>

