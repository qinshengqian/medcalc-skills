---
name: SpO₂/FiO₂ Ratio
description: Calculates the SpO₂/FiO₂ (SF) ratio, a non-invasive surrogate for the PaO₂/FiO₂ ratio used to assess oxygenation impairment and classify ARDS severity in patients on supplemental oxygen or mechanical ventilation.
inputs:
  - name: spo2
    type: float
    description: Peripheral oxygen saturation (SpO₂) in percent (%)
  - name: fio2
    type: float
    description: Fraction of inspired oxygen (FiO₂) in percent (%)
outputs:
  - name: sf_ratio
    type: float
    description: The SpO₂/FiO₂ ratio
  - name: ards_severity
    type: string
    description: ARDS severity classification based on SF ratio
---

# SpO₂/FiO₂ Ratio

## Description
The SpO₂/FiO₂ (SF) ratio is a non-invasive alternative to the PaO₂/FiO₂ (PF) ratio for assessing the severity of oxygenation impairment. It uses pulse oximetry (SpO₂) instead of requiring an arterial blood gas draw, making it particularly useful for rapid bedside assessment and serial monitoring.

## Clinical Use Case
The SF ratio is used when:
- A quick assessment of oxygenation impairment is needed before arterial blood gas results are available
- Serial monitoring of oxygenation in patients on supplemental oxygen or mechanical ventilation
- ARDS screening and severity classification in resource-limited settings
- Avoiding unnecessary arterial punctures in critically ill patients

## Calculation Steps
1. Obtain the patient's current SpO₂ (%) from pulse oximetry
2. Obtain the current FiO₂ (%) from ventilator settings or supplemental oxygen device
3. Convert FiO₂ from percentage to a fraction (divide by 100)
4. Calculate: SF Ratio = SpO₂ (%) / FiO₂ (fraction) = SpO₂ / (FiO₂% / 100)

## Data Retrieval Strategy
The calculator retrieves SpO₂ and FiO₂ values from the EHR using a prioritized multi-step strategy:

### Step 1: Ventilator/Intubation Data (highest priority for intubated patients)
When the patient is intubated, the script first extracts ventilator settings and ABG data from clinical text:
- Searches for "Post-intubation", "ventilator settings", "ABG on FiO₂", and PEEP/PIP patterns
- Extracts FiO₂, PaO₂, PaCO₂, PEEP, and PIP from the ventilator section
- If no explicit SpO₂ is documented on the ventilator, estimates SpO₂ from PaO₂ using the Hill equation
- pH adjustment: If no measured pH is available from the lab, estimates pH from PaCO₂ using the approximation pH ≈ 7.40 − 0.008 × (PaCO₂ − 40) to account for respiratory acidosis/alkalosis (Bohr effect: Δlog P50 = −0.48 × ΔpH)

### Step 2: Paired SpO₂/FiO₂ from Clinical Text
If no ventilator data is found, searches text fields for temporally paired SpO₂+FiO₂ readings:
- **Source order**: `admission_record` fields first, then `examination_report` fields
- **Device-specific parsing**: Recognizes room air, nasal cannula, non-rebreather mask (NRB), HFNC, and explicit FiO₂ settings
- **Pairing logic**: Extracts ALL SpO₂/FiO₂ pairs and prioritizes by clinical relevance (explicit FiO₂ > HFNC > NRB > nasal cannula > room air)
- Avoids cross-context mis-pairing (e.g., room air SpO₂ paired with nasal cannula FiO₂)

### Step 3: Laboratory Result Table
Fills missing values from `laboratory_result` table using multiple name patterns for SpO₂ and FiO₂

### Step 4: Individual Value Extraction from Text
If values are still missing, extracts individual SpO₂ or FiO₂ from text sources without requiring temporal pairing

### Step 5: SpO₂ Estimation from PaO₂ (fallback)
If no direct SpO₂ is available, estimates SpO₂ from PaO₂ using the Hill equation for the oxyhemoglobin dissociation curve, adjusting P50 for pH via the Bohr effect

**Note**: FiO₂ may be stored as a fraction (0.21–1.0) or percentage (21–100); the script handles both formats automatically.
**Note**: FiO₂ ranges (e.g., "FiO2 0.50→0.80") are handled by taking the first (lower) value.
**Note**: When no explicit FiO₂ is documented but device flow rate is mentioned:
  - Nasal cannula: estimates FiO₂ using +4% per L/min (room air 21% + 4% × flow), capped at 45% (6 L/min max)
  - Non-rebreather mask (NRB): estimates FiO₂ from flow rate (e.g., 15 L/min ≈ 95%)
  - HFNC: uses explicit FiO₂ if documented, or estimates from flow rate
**Note**: SpO₂ modifiers such as "about", "~", or "approximately" are handled by the extraction logic.
**Note**: When pH is unavailable, it is estimated from PaCO₂ to improve SpO₂ estimation accuracy in patients with respiratory acidosis.

## Interpretation
The SF ratio correlates with the PaO₂/FiO₂ ratio and can be used to classify ARDS severity:

| SF Ratio | Equivalent PF Ratio | ARDS Category |
|----------|---------------------|---------------|
| > 235    | > 300               | No ARDS       |
| 181–235  | 200–300             | Mild ARDS     |
| 121–180  | 100–200             | Moderate ARDS |
| ≤ 120    | ≤ 100               | Severe ARDS   |

Note: These cutoffs are derived from correlation studies (Brown et al.) and are approximations. When SpO₂ > 97%, the SF ratio loses discrimination due to the flat upper portion of the oxyhemoglobin dissociation curve.

## References
- Brown SM, et al. Nonlinear Imputation of PaO₂/FiO₂ From SpO₂/FiO₂ Among Mechanically Ventilated Patients in the ICU. Crit Care Med. 2017;45(8):1313-1319.
- Rice TW, et al. Comparison of the SpO₂/FiO₂ ratio and the PaO₂/FiO₂ ratio in patients with acute lung injury or ARDS. Chest. 2007;132(2):410-417.

## How to Run

python "SpO2-FiO2 Ratio/scripts/main.py" --patient_id <PATIENT_ID>