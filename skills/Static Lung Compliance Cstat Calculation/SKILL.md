---
name: Static Lung Compliance (Cstat) Calculation
description: Calculates static lung compliance from tidal volume, plateau pressure, and PEEP to assess lung stiffness in mechanically ventilated patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
  - name: tidal_volume
    type: float
    description: Exhaled tidal volume in mL
  - name: plateau_pressure
    type: float
    description: Plateau pressure measured via inspiratory hold in cmH2O
  - name: peep
    type: float
    description: Positive end-expiratory pressure in cmH2O
outputs:
  - name: cstat
    type: float
    description: Static lung compliance in mL/cmH2O
  - name: interpretation
    type: string
    description: Clinical interpretation of the Cstat value
---

# Static Lung Compliance (Cstat) Calculation

## Description
Static lung compliance (Cstat) measures the elastic properties of the respiratory system during a no-flow condition (inspiratory hold). It reflects the distensibility of the lung-chest wall unit and is a critical parameter in managing mechanically ventilated patients, particularly those with ARDS.

## Clinical Use Case
- Assessing lung stiffness/recovery in ARDS patients
- Evaluating readiness for spontaneous breathing trials
- Guiding PEEP and tidal volume optimization
- Monitoring respiratory system mechanics over time

## Calculation Steps
1. Ensure the patient is on volume-control ventilation with a square flow pattern
2. Perform an inspiratory hold maneuver to obtain plateau pressure (Pplat)
3. Record the set PEEP level
4. Record the exhaled tidal volume (VT)
5. Calculate: **Cstat = VT / (Pplat - PEEP)**
6. Result is expressed in mL/cmH2O

## Interpretation
| Cstat Range | Interpretation |
|-------------|----------------|
| 60–100 mL/cmH2O | Normal lung compliance |
| 40–60 mL/cmH2O | Mildly reduced compliance |
| 20–40 mL/cmH2O | Moderately reduced compliance (typical in moderate ARDS) |
| < 20 mL/cmH2O | Severely reduced compliance (severe ARDS or significant restrictive disease) |

### Key Clinical Considerations
- **Normal Cstat**: 60–100 mL/cmH2O in a healthy adult
- **ARDS patients**: Typically present with Cstat of 20–40 mL/cmH2O; values improving toward 40–60 suggest meaningful recovery
- **Weaning readiness**: A Cstat ≥ 30–40 mL/cmH2O generally suggests adequate lung mechanics to consider a spontaneous breathing trial
- **Low Cstat with high Pplat**: Suggests overdistension — consider reducing VT or PEEP
- **Low Cstat with low driving pressure**: May indicate chest wall stiffness rather than lung pathology

## How to Run
bash
python "Static Lung Compliance Cstat Calculation/scripts/main.py" --patient_id <PATIENT_ID> [--tidal_volume <VT>] [--plateau_pressure <PPLAT>] [--peep <PEEP>]


Optional arguments override database values:
- `--tidal_volume`: Exhaled tidal volume in mL
- `--plateau_pressure`: Plateau pressure in cmH2O
- `--peep`: PEEP in cmH2O

The script will:
1. Use command-line overrides if provided; otherwise query the EHR for ventilator parameters (VT, Pplat, PEEP) from the latest examination reports
2. If neither overrides nor database values are available, use default values (VT=380, Pplat=22, PEEP=12)
3. Calculate Cstat = VT / (Pplat - PEEP)
4. Provide clinical interpretation based on the result

## References
- Acute Respiratory Distress Syndrome Network. (2000). Ventilation with lower tidal volumes as compared with traditional tidal volumes for acute lung injury and the acute respiratory distress syndrome. NEJM, 342(18), 1301-1308.
- Pelosi P, et al. (2001). Respiratory system mechanics in ARDS patients. Intensive Care Medicine.
- Tobin MJ. (2001). Principles and Practice of Mechanical Ventilation. McGraw-Hill.