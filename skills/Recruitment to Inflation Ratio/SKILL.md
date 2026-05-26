---
name: Recruitment to Inflation Ratio
description: Calculates the R/I Ratio to characterize lung recruitability and personalize PEEP settings in mechanically ventilated ARDS patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: ri_ratio
    type: float
    description: The Recruitment-to-Inflation ratio
  - name: c_baby
    type: float
    description: Compliance of the already-inflated 'baby lung' at low PEEP (mL/cmH2O)
  - name: c_recruited
    type: float
    description: Compliance of the recruited lung units (mL/cmH2O)
  - name: v_recruited
    type: float
    description: Recruited volume (mL)
  - name: interpretation
    type: string
    description: Clinical interpretation of the R/I Ratio
---

# Recruitment to Inflation Ratio

## Description
The Recruitment-to-Inflation (R/I) Ratio is a bedside tool that quantifies lung recruitability in mechanically ventilated patients with ARDS. It compares the compliance of recruited lung units to the compliance of already-inflated lung (the "baby lung") to determine whether higher PEEP is likely to recruit additional alveoli or simply overdistend already-open lung units.

## Clinical Use Case
- Used in ICU patients with ARDS on mechanical ventilation to guide PEEP titration
- Performed during a PEEP decrement maneuver (e.g., dropping PEEP from high to low)
- Helps distinguish patients who may benefit from higher PEEP (recruiters) from those who may be harmed by it (overdistenders)

## Calculation Steps

1. **Determine effective end-expiratory pressure at low PEEP**: PEEP_eff = max(PEEP_low, AOP)
2. **Calculate driving pressure at low PEEP**: DP = Pplat_low - PEEP_eff
3. **Calculate compliance of the baby lung (already-inflated lung)**: C_baby = Vt_set / DP
4. **Calculate expected volume change from compliance alone**: ΔV_expected = C_baby × ΔPEEP
5. **Calculate recruited volume**: V_recruited = Release_volume - ΔV_expected
6. **Calculate compliance of recruited lung**: C_recruited = V_recruited / ΔPEEP
7. **Calculate R/I Ratio**: R/I = C_recruited / C_baby

### Required Parameters
- **High PEEP** (cmH2O): PEEP level before decrement
- **Low PEEP** (cmH2O): PEEP level after decrement
- **Airway Opening Pressure (AOP)** (cmH2O): Lower inflection point; pressure at which airways begin to open
- **Set Tidal Volume** (mL): Prescribed VT in volume-controlled mode
- **Release Volume** (mL): Volume released during PEEP decrement maneuver (difference between exhaled VT at high and low PEEP)
- **Plateau Pressure at Low PEEP** (cmH2O): Measured plateau pressure after PEEP reduction

### Optional Parameters
- **Exhaled VT at Low PEEP** (mL): When provided, used for C_baby calculation instead of set VT, as it better represents the actual baby lung compliance at low PEEP

## Interpretation

| R/I Ratio | Interpretation | Clinical Action |
|-----------|---------------|----------------|
| ≥ 0.5 | Significant recruitability | Higher PEEP may be beneficial; consider PEEP optimization |
| < 0.5 | Minimal recruitability | Higher PEEP likely causes overdistension; consider lower PEEP strategy |

- R/I Ratio of ~0.5 represents the median value in the original Chen et al. (2020) cohort
- Patients with R/I ≥ 0.5 tend to show improved oxygenation and reduced driving pressure with higher PEEP
- Patients with R/I < 0.5 tend to show overdistension and increased driving pressure with higher PEEP

## References
1. Chen L, Del Sorbo L, Grieco DL, et al. Recruitment-to-inflation ratio for bedside assessment of recruitability: a validation study. Am J Respir Crit Care Med. 2020;201(9):1143-1149.
2. Grieco DL, Chen L, Dres M, Brochard L. Recruitment-to-inflation ratio assessed by intensive care ventilator. Am J Respir Crit Care Med. 2019;199(8):1066-1067.

## Data Source
Ventilator mechanics parameters are retrieved from multiple EHR sources (in priority order):

1. **Primary**: `examination_report` table, from records with `exam_item_name` containing 'Ventilator'. The `exam_findings` field contains the parameters.

2. **Secondary**: `admission_record` table, from both `document_content` and `special_examination` fields which contain clinical narrative text with ventilator parameters. The `special_examination` field typically contains structured ventilator mechanics data from PEEP trials.

3. **Tertiary**: `order_inpatient` table, from the `specification` field of 'Invasive mechanical ventilation' orders which may contain initial ventilator settings (e.g., 'VT 420 mL; RR 24/min; PEEP 10 cm H2O; FiO2 60%').

4. **Additional**: `laboratory_result` and `anethesia_record` tables for supplementary data.

Parameters are extracted using regex patterns from free-text descriptions such as:
   - 'VT 420 mL'
   - 'Plateau pressure 25 cm H2O at low PEEP 8'
   - 'Plateau pressure 28 cm H2O at PEEP 10 cm H2O (26 cm H2O at PEEP 10)'
   - 'airway opening pressure 5 cm H2O'
   - 'high PEEP 18 cm H2O with exhaled VT 420 mL'
   - 'exhaled VT from high to low PEEP 360 mL'
   - 'reduction from PEEP 18 to 10 cm H2O produced 230 mL exhaled volume'

Extracted parameters:
- Set VT (mL)
- PEEP at low setting (cm H2O)
- Plateau pressure at low PEEP (cm H2O)
- Airway opening pressure (cm H2O)
- High PEEP (cm H2O)
- Exhaled VT at high PEEP (mL)
- Exhaled volume released stepping from high to low PEEP (mL)

## Partial Analysis (When Release Volume Is Unavailable)

When the release volume from the PEEP decrement maneuver is not documented in the EHR, the calculator provides a **partial analysis** with:

1. **All calculable parameters**: C_baby, expected ΔV from compliance alone, driving pressure at low PEEP
2. **Recruitability threshold**: The minimum release volume needed for R/I ≥ 0.5 (significant recruitability)
3. **Sensitivity analysis**: A table showing R/I ratios for hypothetical release volumes ranging from overdistension to significant recruitment
4. **Clinical interpretation guide**: Clear thresholds for recruitable vs. non-recruitable vs. overdistension
5. **Next steps**: Instructions for performing the formal PEEP decrement maneuver and re-running with measured values

This allows clinicians to understand what release volume they would need to observe during the maneuver to classify the patient as having significant recruitability.

## How to Run
bash
python "Recruitment to Inflation Ratio/scripts/main.py" --patient_id <PATIENT_ID>

Optional overrides:
python "Recruitment to Inflation Ratio/scripts/main.py" --patient_id <PATIENT_ID> --release_volume <VALUE> --high_peep <VALUE> --low_peep <VALUE>

