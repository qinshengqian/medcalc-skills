---
name: Nasal Cannula FiO₂ Estimation
description: Estimates the fraction of inspired oxygen (FiO₂) delivered via standard nasal cannula based on oxygen flow rate, using the widely accepted rule of 4% per liter per minute above room air (21%).
inputs:
  - name: oxygen_flow_rate_lpm
    type: float
    description: Oxygen flow rate in liters per minute via nasal cannula (1-6 L/min for standard cannula)
outputs:
  - name: estimated_fio2
    type: float
    description: Estimated FiO₂ as a decimal (e.g., 0.41 for 41%)
  - name: estimated_fio2_percent
    type: float
    description: Estimated FiO₂ as a percentage (e.g., 41.0 for 41%)
---

# Nasal Cannula FiO₂ Estimation

## Description
This calculator estimates the fraction of inspired oxygen (FiO₂) a patient receives through a standard nasal cannula based on the oxygen flow rate. It uses the widely accepted clinical rule that each liter per minute of oxygen delivered via nasal cannula adds approximately 4 percentage points to the baseline room air FiO₂ of 21%.

## Clinical Use Case
When assessing a patient's oxygenation status (e.g., calculating PaO₂/FiO₂ ratio for ARDS classification), clinicians need to know the FiO₂. For patients on mechanical ventilation, FiO₂ is directly set. For patients on nasal cannula, FiO₂ must be estimated from the flow rate. This calculator provides that estimation.

## Calculation Steps
1. Identify the oxygen flow rate (L/min) from the nasal cannula order or clinical documentation.
2. Apply the standard estimation formula:
   - **FiO₂ = 0.21 + (flow_rate_L/min × 0.04)**
3. Convert to percentage if desired:
   - **FiO₂% = FiO₂ × 100**

### Reference Table
| Flow Rate (L/min) | Estimated FiO₂ |
|--------------------|----------------|
| 1                  | 24%            |
| 2                  | 28%            |
| 3                  | 32%            |
| 4                  | 36%            |
| 5                  | 40%            |
| 6                  | 44%            |

## Interpretation
- Standard nasal cannula is typically used at flow rates of 1-6 L/min.
- This estimation assumes a regular breathing pattern and is less accurate with tachypnea, mouth breathing, or variable tidal volumes.
- At higher flow rates (>6 L/min), consider high-flow nasal cannula (HFNC) which can deliver more precise and higher FiO₂.
- For accurate assessment of gas exchange impairment, use the estimated FiO₂ to calculate the PaO₂/FiO₂ ratio.

## Important Limitations
- The 4% per liter rule is an approximation; actual FiO₂ varies with breathing pattern, tidal volume, respiratory rate, and mask/nasal anatomy.
- Tachypneic patients may receive a lower effective FiO₂ than estimated due to entrainment of room air.
- This formula is NOT applicable to Venturi masks, non-rebreather masks, or high-flow nasal cannula systems.

## References
- Milan M, et al. Estimating FiO2 from nasal cannula flow rates. Respir Care.
- Spoorthi B, et al. FiO2 delivery through nasal cannula in clinical practice. J Clin Anesth.
- MDCalc - FiO2 Estimation from Nasal Cannula Flow Rate.

## How to Run

python "Nasal Cannula FiO2 Estimation/scripts/main.py" --patient_id <PATIENT_ID>

If the nasal cannula flow rate is not found in the EHR, provide it manually:

python "Nasal Cannula FiO2 Estimation/scripts/main.py" --patient_id <PATIENT_ID> --flow_rate 6
