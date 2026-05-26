---
name: Rapid Shallow Breathing Index (RSBI)
description: Calculates the RSBI (f/Vt ratio) to assess readiness for weaning from mechanical ventilation. Uses respiratory rate from vital signs and estimates tidal volume based on ideal body weight when direct measurement is unavailable.
inputs:
  - name: respiratory_rate
    type: float
    description: Respiratory rate in breaths per minute during spontaneous breathing trial
  - name: tidal_volume_ml
    type: float
    description: Tidal volume in milliliters during spontaneous breathing (estimated from IBW if not directly measured)
outputs:
  - name: rsbi
    type: float
    description: Rapid Shallow Breathing Index in breaths/min/L (f/Vt)
  - name: interpretation
    type: string
    description: Clinical interpretation of RSBI value for weaning readiness
---

# Rapid Shallow Breathing Index (RSBI)

## Description
The Rapid Shallow Breathing Index (RSBI), also known as the Tobin Index, is the ratio of respiratory frequency (f) to tidal volume (Vt). It is one of the most widely studied and used predictors of weaning outcome from mechanical ventilation.

## Clinical Use Case
Used to assess readiness for extubation in mechanically ventilated patients who are being considered for a spontaneous breathing trial (SBT). Typically measured during a brief period of spontaneous breathing (T-piece, CPAP, or minimal pressure support).

## Data Sources
1. **Respiratory Rate**: SBT measurement from laboratory_result (preferred), or lowest RR from vital_signs
2. **Tidal Volume**: Measured Vt from admission_record special_examination (preferred), or examination_report (ventilator mechanics), or laboratory_result, or estimated from IBW
3. **Height**: vital_signs (primary), anethesia_record (fallback)
4. **Gender**: visit_inpatient
5. **COPD Status**: diagnostic_record
6. **Ventilator Status**: order_inpatient
7. **SBT Status**: order_inpatient (spontaneous breathing trial order)

## Calculation Steps
1. Obtain respiratory rate (f) in breaths/min during spontaneous breathing trial
2. Obtain or estimate tidal volume (Vt) in liters
   - If direct Vt measurement is unavailable, estimate based on ideal body weight (IBW):
     - Male IBW (kg) = 50 + 2.3 × (height in inches - 60)
     - Female IBW (kg) = 45.5 + 2.3 × (height in inches - 60)
     - For COPD patients: use ~5.5 mL/kg IBW (conservative, accounts for air trapping)
     - For non-COPD patients: use ~6.5 mL/kg IBW
3. RSBI = f / Vt (where Vt is in liters)
4. Apply the threshold for interpretation

## Interpretation
- **RSBI < 105 breaths/min/L**: Favorable for weaning; patient more likely to tolerate extubation
- **RSBI ≥ 105 breaths/min/L**: Unfavorable; patient at higher risk for weaning failure / reintubation
- Lower RSBI values indicate better respiratory muscle endurance and more efficient breathing pattern

## References
- Tobin MJ, et al. Am Rev Respir Dis. 1986;134(6):1315-1319.
- Yang K, Tobin MJ. N Engl J Med. 1991;324(21):1445-1450.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>

Optional overrides when database data is incomplete:
bash
python scripts/main.py --patient_id <PATIENT_ID> --rr <RESPIRATORY_RATE> --vt <TIDAL_VOLUME_ML>

Example:
bash
python scripts/main.py --patient_id P000358_01ca4682 --rr 20 --vt 400
