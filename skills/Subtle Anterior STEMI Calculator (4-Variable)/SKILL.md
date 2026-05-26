---
name: Subtle Anterior STEMI Calculator (4-Variable)
description: Differentiates benign early repolarization from subtle anterior STEMI (LAD occlusion) using 4 ECG variables
inputs:
  - name: STE60V3
    type: float
    description: ST segment elevation at 60 ms after the J-point in lead V3 (mm)
  - name: QTc
    type: float
    description: Bazett-corrected QT interval (msec)
  - name: QRSV2
    type: float
    description: Total QRS amplitude in lead V2 (mm)
  - name: RAV4
    type: float
    description: R-wave amplitude in lead V4 (mm)
outputs:
  - name: score
    type: float
    description: 4-variable formula score; >18.2 indicates LAD occlusion
  - name: interpretation
    type: string
    description: Whether findings suggest subtle anterior STEMI or benign early repolarization
---

# Subtle Anterior STEMI Calculator (4-Variable)

## Description
The 4-Variable Subtle Anterior STEMI Calculator (Smith Formula) differentiates normal variant ST-segment elevation (benign early repolarization) from subtle left anterior descending (LAD) coronary artery occlusion in patients presenting with chest pain and borderline anterior ST elevation on ECG.

This calculator replaces the older 3-variable version and is recommended by both MDCalc and Dr. Stephen Smith.

## Clinical Use Case
Use this calculator when:
- A patient presents with chest pain
- ECG shows ≥1 mm ST elevation in ≥1 of precordial leads V2-V4
- The differential diagnosis is subtle LAD occlusion vs. benign early repolarization
- There are NO features that make LAD occlusion obvious (see exclusions below)

**Do NOT use if any of the following are present (these indicate obvious STEMI, not subtle):**
- >5 mm ST elevation
- Non-concave (convex) ST elevation
- Inferior reciprocal changes
- Anterior ST depression
- Terminal QRS distortion in V2 or V3
- Q waves in V2-V4
- T wave inversion in V2-V6

## Calculation Steps

### Step 1: Obtain ECG Measurements
- **STE60V3**: Measure ST elevation at 60 ms after the J-point in lead V3, relative to the PR segment (in mm)
- **QTc**: Use the computerized Bazett-corrected QT interval (in msec)
- **QRSV2**: Measure the entire QRS amplitude (R-wave + S-wave depth) in lead V2 (in mm)
- **RAV4**: Measure the R-wave amplitude in lead V4 (in mm)

### Step 2: Apply the Formula

Score = (1.062 × STE60V3) + (0.052 × QTc) − (0.151 × QRSV2) − (0.268 × RAV4)


### Step 3: Interpret the Result
- **Score > 18.2**: Consistent with LAD occlusion (Subtle Anterior STEMI)
- **Score ≤ 18.2**: Consistent with benign early repolarization

## Interpretation

| Score Range | Interpretation | Clinical Action |
|-------------|---------------|-----------------|
| > 18.2 | Consistent with subtle anterior STEMI (LAD occlusion) | Cath lab activation appropriate; at minimum, very frequent serial ECGs and echocardiography |
| ≤ 18.2 | Consistent with benign early repolarization | Proceed with caution if STEMI otherwise suspected; do not let a negative result dissuade clinical judgment |

**Important caveat from Dr. Smith**: Sensitivity is more important than specificity. Do not let a value below the cutoff dissuade you if you think the diagnosis is LAD occlusion based on clinical context.

## Handling Missing ECG Parameters

When QRSV2 and/or RAV4 are not available in the ECG report, the calculator:
1. Estimates missing values based on patient demographics (age, gender, hypertension status, LVEF)
2. Calculates the score using best estimates
3. Runs a sensitivity analysis across plausible ranges of the estimated parameters
4. Reports what percentage of combinations yield scores above/below the cutoff

Clinical estimate logic for elderly male with HTN and LV dysfunction:
- QRSV2: Base 18 mm → +2 if HTN → -2 if LVEF <50%
- RAV4: Base 14 mm → +1 if HTN → -1 if LVEF <50%

## How to Run
bash
python "Subtle Anterior STEMI Calculator (4-Variable)/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for ECG examination reports, admission records, echo data, and patient demographics
2. Extract STE60V3, QTc, QRSV2, and RAV4 values from the exam findings
3. If QRSV2 or RAV4 are missing, estimate them based on clinical context
4. Calculate the 4-variable score
5. Run sensitivity analysis if estimates were used
6. Output the result and interpretation

## References
- Driver BE, Smith SW. A new 4-variable formula to differentiate normal variant ST segment elevation in V2-V4 (early repolarization) from subtle left anterior descending coronary occlusion. Journal of Electrocardiology. 2017.
- Smith SW et al. Electrocardiographic Differentiation of Early Repolarization From Subtle Anterior ST-Segment Elevation Myocardial Infarction. Annals of Emergency Medicine. June 2012.
- Bozbeyoglu E et al. A tale of two formulas: Differentiation of subtle anterior MI from benign ST segment elevation. Annals of Noninvasive Electrocardiology. 2018 Nov; 23(6):e12568.