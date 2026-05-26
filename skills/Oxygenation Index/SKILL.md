---
name: Oxygenation Index
description: Calculates the Oxygenation Index (OI) and P/F ratio to assess severity of hypoxemia and lung oxygenation efficiency, commonly used in pediatric and neonatal critical care.
inputs:
  - name: fio2
    type: float
    description: Fraction of inspired oxygen in percentage (e.g., 60 for 60%)
  - name: map
    type: float
    description: Mean Airway Pressure in cm H2O
  - name: pao2
    type: float
    description: Partial pressure of arterial oxygen in mm Hg
outputs:
  - name: oxygenation_index
    type: float
    description: Oxygenation Index value (OI = FiO2% x MAP / PaO2)
  - name: pf_ratio
    type: float
    description: PaO2/FiO2 ratio in mm Hg
---

# Oxygenation Index

## Description
The Oxygenation Index (OI) is a calculation used to assess the severity of hypoxemia and the efficiency of oxygen exchange in the lungs. It incorporates the ventilator support required (FiO2 and Mean Airway Pressure) relative to the oxygenation achieved (PaO2). It is widely used in pediatric and neonatal critical care to guide decisions about escalation of respiratory support, including HFOV and ECMO. It is also applicable in adult critical care for ARDS severity assessment.

## Clinical Use Case
- Assessing severity of hypoxemic respiratory failure in ventilated patients
- Guiding escalation of respiratory support (conventional ventilation -> HFOV -> ECMO)
- Monitoring trajectory of lung injury in ARDS, pneumonia, or traumatic brain injury with secondary lung injury
- Particularly important in pediatric/neonatal ICUs, but also used in adult ICUs for severe ARDS

## Calculation Steps
1. **Obtain FiO2** (%): The fraction of inspired oxygen setting on the ventilator (e.g., 60%)
2. **Obtain Mean Airway Pressure (MAP)** (cm H2O): The mean airway pressure from the ventilator
3. **Obtain PaO2** (mm Hg): From the most recent arterial blood gas
4. **Calculate OI**: OI = (FiO2% x MAP) / PaO2
5. **Calculate P/F Ratio**: P/F = PaO2 / (FiO2 / 100)

## Interpretation

### Oxygenation Index (OI)
| OI Range | Severity | Clinical Action |
|----------|----------|----------------|
| < 5 | Normal / No significant hypoxemia | Continue current support |
| 5-15 | Mild to moderate hypoxemia | Optimize conventional ventilation |
| 15-25 | Moderate to severe hypoxemia | Consider HFOV; prepare for possible ECMO |
| 25-40 | Severe hypoxemia | Strongly consider ECMO |
| > 40 | Very severe hypoxemia | ECMO indicated; high mortality risk |

### P/F Ratio (Berlin Criteria for ARDS)
| P/F Range | Category |
|-----------|----------|
| > 300 | Normal |
| 200-300 | Mild ARDS |
| 100-200 | Moderate ARDS |
| < 100 | Severe ARDS |

## References
- Pediatric Acute Lung Injury Consensus Conference (PALICC) guidelines
- Berlin Definition of ARDS (JAMA 2012)
- Neonatal ECMO eligibility criteria (ELSO guidelines)

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID> --fio2 <FIO2_PERCENT> --map <MAP_CMH2O>


The script will automatically query the EHR database for PaO2 from laboratory results.

**Important:** When `--fio2` is provided as an override, the script uses it not only as the FiO2 input for the OI calculation but also to identify the correct ABG panel—matching the provided FiO2 to the corresponding FiO2 entry in the lab results, then pairing it with the nearest PaO2 value from the same panel. This ensures accurate PaO2/FiO2 pairing when multiple blood gas panels exist.

**FiO2 Fraction Handling:** The EHR may store FiO2 as a fraction (e.g., 0.90 for 90%) with unit 'fraction'. The script automatically detects and converts fractional FiO2 values to percentages for consistent matching and calculation.

- `--fio2` (required): FiO2 in percentage (e.g., 90 for 90%)
- `--map` (required): Mean Airway Pressure in cm H2O
- If FiO2 is found in the EHR without an override, the first (most recent) value is used.
