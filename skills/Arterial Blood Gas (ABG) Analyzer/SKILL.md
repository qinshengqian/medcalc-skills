---
name: Arterial Blood Gas (ABG) Analyzer
description: Interprets ABG values to determine acid-base status, oxygenation, alveolar-arterial gradient, and concurrent metabolic processes.
inputs:
  - name: pH
    type: float
    description: Arterial pH (normal 7.35-7.45)
  - name: PaCO2
    type: float
    description: Partial pressure of arterial CO2 in mmHg (normal 35-45)
  - name: PaO2
    type: float
    description: Partial pressure of arterial O2 in mmHg (normal 80-100)
  - name: HCO3
    type: float
    description: Bicarbonate concentration in mEq/L (normal 22-26)
  - name: sodium
    type: float
    description: Serum sodium in mEq/L (for anion gap calculation)
  - name: chloride
    type: float
    description: Serum chloride in mEq/L (for anion gap calculation)
  - name: albumin
    type: float
    description: Serum albumin in g/dL (for corrected anion gap)
  - name: age
    type: integer
    description: Patient age in years (for expected A-a gradient)
  - name: FiO2
    type: float
    description: Fraction of inspired oxygen (default 0.21 for room air)
  - name: weight
    type: float
    description: Patient weight in kg (for bicarbonate deficit calculation)
outputs:
  - name: acid_base_disorder
    type: string
    description: Primary and concurrent acid-base disorder(s)
  - name: compensation_assessment
    type: string
    description: Whether compensation is appropriate (acute vs chronic)
  - name: anion_gap
    type: float
    description: Calculated anion gap
  - name: corrected_anion_gap
    type: float
    description: Albumin-corrected anion gap
  - name: a_a_gradient
    type: float
    description: Alveolar-arterial oxygen gradient
  - name: pao2_fio2_ratio
    type: float
    description: PaO2/FiO2 ratio (P/F ratio)
  - name: bicarbonate_deficit_full
    type: float
    description: Bicarbonate deficit in mEq for full correction to HCO3 24 mEq/L
  - name: bicarbonate_deficit_initial
    type: float
    description: Interprets ABG values to determine acid-base status, oxygenation, alveolar-arterial gradient, and concurrent metabolic processes.
---

# Arterial Blood Gas (ABG) Analyzer

## Description
Systematically interprets arterial blood gas values to determine acid-base status, adequacy of compensation, oxygenation, and the presence of concurrent metabolic disturbances. Calculates the anion gap (with albumin correction), alveolar-arterial gradient, and P/F ratio.

## Clinical Use Case
Used in critically ill patients to:
- Identify primary acid-base disorders and mixed disturbances
- Assess adequacy of respiratory compensation
- Evaluate oxygenation and A-a gradient for intrinsic pulmonary pathology
- Calculate P/F ratio for ARDS classification
- Detect occult metabolic acidosis via anion gap and delta-delta analysis

## Calculation Steps

### Step 1: Determine Primary Disorder
- pH < 7.35 → acidemia; pH > 7.45 → alkalemia
- Check PaCO2 and HCO3 to identify respiratory vs metabolic primary

### Step 2: Assess Compensation
- Respiratory alkalosis (acute): expected HCO3 = 24 - 0.2 × (40 - PaCO2)
- Respiratory alkalosis (chronic): expected HCO3 = 24 - 0.5 × (40 - PaCO2)
- Respiratory acidosis (acute): expected HCO3 = 24 + 0.1 × (PaCO2 - 40)
- Respiratory acidosis (chronic): expected HCO3 = 24 + 0.35 × (PaCO2 - 40)
- Metabolic acidosis: expected PaCO2 = 1.5 × HCO3 + 8 ± 2 (Winter's formula)
- Metabolic alkalosis: expected PaCO2 = 0.7 × HCO3 + 21 ± 2

### Step 3: Anion Gap
- AG = Na - Cl - HCO3
- Corrected AG = AG + 2.5 × (4.0 - Albumin)
- Normal AG ≈ 12 (range 8-12)

### Step 4: Delta-Delta (if AG elevated)
- ΔAG = Corrected AG - 12
- ΔHCO3 = 24 - HCO3
- ΔΔ ratio = ΔAG / ΔHCO3
  - < 1: concurrent NAGMA
  - 1-2: pure AGMA
  - > 2: concurrent metabolic alkalosis

### Step 5: Alveolar-Arterial Gradient
- PAO2 = FiO2 × (Patm - PH2O) - PaCO2/R
  - Patm = 760 mmHg, PH2O = 47 mmHg, R = 0.8
- A-a gradient = PAO2 - PaO2
- Expected A-a gradient = (Age/4) + 4 mmHg

### Step 6: P/F Ratio
- P/F = PaO2 / FiO2
- ≥ 400: Normal
- 300-400: Mild ARDS
- 100-200: Moderate ARDS
- < 100: Severe ARDS

### Step 7: Bicarbonate Deficit
- HCO3 deficit (mEq) = 0.4 × weight(kg) × (target HCO3 - measured HCO3)
- 0.4 = apparent volume of distribution of bicarbonate (L/kg)
- Full correction target: HCO3 → 24 mEq/L
- Initial conservative target: HCO3 → 10 mEq/L
- Note: In toxic alcohol ingestion, bicarbonate therapy is adjunct only; antidotal therapy and dialysis are primary

## Interpretation
The output provides a structured interpretation of the patient's acid-base status, oxygenation, and identifies mixed disturbances that may require specific treatment.

## References
- Narins RG, Emmett M. Simple and mixed acid-base disorders: a practical approach. Medicine. 1980.
- Rose BD, Post TW. Clinical Physiology of Acid-Base and Electrolyte Disorders. 5th ed.
- Berlin definition of ARDS. JAMA. 2012.

## How to Run
bash
python "Arterial Blood Gas (ABG) Analyzer/scripts/main.py" --patient_id <PATIENT_ID>

Optional CLI overrides for missing data:
  --ph <float>       Arterial blood pH
  --paco2 <float>    PaCO2 in mmHg
  --hco3 <float>     Bicarbonate in mEq/L
  --pao2 <float>     PaO2 in mmHg (if not in DB, estimated from SpO2)
  --fio2 <float>     FiO2 as decimal (default 0.21)
  --age <int>        Patient age in years
  --weight <float>   Patient weight in kg (for bicarbonate deficit)

Notes:
- If PaO2 is not found in the database, the script will attempt to estimate it from SpO2
  using a simplified oxyhemoglobin dissociation curve
- Patient age is queried from patient_information first, then from examination_report as fallback
- FiO2 can be passed as decimal (0.90) or percentage (90); values >1 are auto-converted
- P/F ratio includes Berlin ARDS classification
