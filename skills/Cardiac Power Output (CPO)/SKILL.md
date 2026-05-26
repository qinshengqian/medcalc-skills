---
name: Cardiac Power Output (CPO)
description: Calculates Cardiac Power Output (CPO) in Watts, integrating mean arterial pressure and cardiac output to assess overall cardiac pump function. Supports echo-derived CO (primary) and Fick-derived CO (fallback). In valvular regurgitation, distinguishes total CPO from forward CPO.
inputs:
  - name: systolic_pressure
    type: float
    description: Systolic blood pressure in mmHg
  - name: diastolic_pressure
    type: float
    description: Diastolic blood pressure in mmHg
  - name: heart_rate
    type: float
    description: Heart rate in beats per minute
  - name: height
    type: float
    description: Height in cm
  - name: weight
    type: float
    description: Weight in kg
  - name: hemoglobin
    type: float
    description: Hemoglobin in g/dL (optional, for Fick fallback)
  - name: lvot_diameter
    type: float
    description: LVOT diameter in cm (from echo, optional)
  - name: lvot_vti
    type: float
    description: LVOT velocity-time integral in cm (from echo, optional)
  - name: mv_annulus
    type: float
    description: Mitral annulus diameter in cm (from echo, optional)
  - name: mv_vti
    type: float
    description: Mitral inflow VTI in cm (from echo, optional)
  - name: sao2
    type: float
    description: Arterial oxygen saturation in percent (0-100, for Fick)
  - name: svo2
    type: float
    description: Mixed venous oxygen saturation in percent (0-100, for Fick)
outputs:
  - name: map
    type: float
    description: Mean Arterial Pressure in mmHg
  - name: total_co
    type: float
    description: Total Cardiac Output in L/min (LVOT-derived, echo method)
  - name: forward_co
    type: float
    description: Forward Cardiac Output in L/min (MV-derived, echo method)
  - name: total_cpo
    type: float
    description: Total Cardiac Power Output in Watts
  - name: forward_cpo
    type: float
    description: Forward Cardiac Power Output in Watts (key metric in valvular regurgitation)
  - name: co
    type: float
    description: Cardiac Output in L/min (Fick method, fallback)
  - name: cpo
    type: float
    description: Cardiac Power Output in Watts (Fick method, fallback)
---

# Cardiac Power Output (CPO)

## Description
Cardiac Power Output (CPO) is a hemodynamic parameter that integrates both pressure generation (MAP) and flow (CO) into a single metric representing the overall pumping capability of the heart. It is one of the strongest independent predictors of mortality in cardiogenic shock.

**Enhanced for valvular regurgitation**: When echo data with both LVOT and mitral inflow measurements are available, the calculator distinguishes between total CPO (LVOT-derived CO) and forward CPO (MV-derived CO). In aortic regurgitation, the LVOT-derived CO includes regurgitant flow and overestimates true systemic perfusion; forward CPO is the more clinically relevant metric.

## Clinical Use Case
CPO is used in the assessment of patients with cardiogenic shock, severe heart failure, or acute valvular regurgitation to:
- Quantify the severity of cardiac pump failure
- Guide decisions about escalation to mechanical circulatory support (MCS)
- Predict in-hospital mortality
- Differentiate between patients who may respond to medical therapy vs. those requiring advanced interventions
- In acute severe AR: reveal the discrepancy between total flow and forward perfusion

## Calculation Steps

### Method 1: Echo-Derived (Primary)

#### Step 1: Calculate Mean Arterial Pressure (MAP)
MAP = DBP + (1/3) × (SBP - DBP)

#### Step 2: Calculate Echo-Derived Volumes
1. LVOT area = π × (LVOT_diameter)² / 4
2. LVOT SV = LVOT area × LVOT VTI
3. MV area = π × (MV_annulus)² / 4
4. MV SV = MV area × MV VTI
5. **AR mode** (detected when MV SV > LVOT SV):
   - Total SV = MV SV (total diastolic filling = pulmonary venous return + regurgitant return)
   - Forward SV = LVOT SV (net forward aortic flow reaching systemic circulation)
   - Regurgitant Volume = Total SV − Forward SV
   - Regurgitant Fraction = (Regurgitant Volume / Total SV) × 100%
6. **Standard mode** (non-AR, when LVOT SV ≥ MV SV):
   - Total SV = LVOT SV
   - Forward SV = MV SV
   - Regurgitant Volume and Fraction calculated similarly

#### Step 3: Calculate Cardiac Outputs
1. Total CO = (Total SV × HR) / 1000 [L/min]
2. Forward CO = (Forward SV × HR) / 1000 [L/min]
3. BSA (Mosteller) = √(Height_cm × Weight_kg / 3600)
4. Total CI = Total CO / BSA
5. Forward CI = Forward CO / BSA

Note: In AR, Total CO = MV-derived CO (overestimates systemic perfusion); Forward CO = LVOT-derived CO (true systemic forward flow).

#### Step 4: Calculate Cardiac Power Output
- Total CPO = (MAP × Total CO) / 451 [Watts]
- Forward CPO = (MAP × Forward CO) / 451 [Watts]

Note: In AR, Forward CPO is the clinically relevant metric—it reflects actual systemic perfusion and pump output reaching the periphery.

### Method 2: Echo-Derived from LV Dimensions (Teichholz + Regurgitant Data)

Used when LVOT/MV Doppler data is unavailable but LVEDD/LVESD and regurgitant data are present in the echo report.

#### Step 1: Calculate MAP (same as above)

#### Step 2: Calculate Total SV from Teichholz Method
1. EDV = (7 / (2.4 + LVEDD)) × LVEDD³  [LVEDD in cm]
2. ESV = (7 / (2.4 + LVESD)) × LVESD³  [LVESD in cm]
3. Total SV = EDV − ESV

**Important**: Teichholz method underestimates SV in dilated ventricles with regional wall motion abnormalities. When reported regurgitant volume exceeds Teichholz-derived SV, total SV is back-calculated from regurgitant data:
- Total SV = Regurgitant Volume / Regurgitant Fraction
- Forward SV = Total SV − Regurgitant Volume

#### Step 3: Calculate Cardiac Outputs and CPO (same as Method 1)

### Method 3: Fick-Derived (Fallback)

#### Step 1: Calculate MAP (same as above)

#### Step 2: Calculate Cardiac Output via Fick's Method
1. BSA = √(Height_cm × Weight_kg / 3600)
2. VO2 = 125 mL/min/m² × BSA
3. CaO2 = Hb × 1.34 × (SaO2/100) [mL/dL]
4. CvO2 = Hb × 1.34 × (SvO2/100) [mL/dL]
5. C(a-v)O2 = CaO2 − CvO2 [mL/dL]
6. CO = VO2 / (C(a-v)O2 × 10) [L/min]

#### Step 3: Calculate CPO
CPO = (MAP × CO) / 451 [Watts]

Where 451 is the unit conversion factor (mmHg·L/min → Watts).

## Interpretation

| CPO (Watts) | Interpretation |
|-------------|---------------|
| ≥ 0.6       | Adequate cardiac power; lower mortality risk |
| 0.53 - 0.59 | Moderately depressed; close monitoring needed |
| 0.44 - 0.52 | Severely depressed; high mortality risk; consider MCS |
| < 0.44      | Critically depressed; very high mortality; MCS strongly considered |

Normal CPO is approximately 0.5–0.7 Watts in healthy individuals.

**Important in valvular regurgitation**: In aortic regurgitation, Forward CPO (LVOT-derived CO) is the clinically relevant metric—Total CPO (MV-derived CO) may appear reassuring despite critically impaired systemic perfusion because it includes regurgitant flow that never reaches the systemic circulation. A forward CPO < 0.6 W in the setting of acute severe AR confirms cardiogenic shock physiology and should prompt urgent surgical intervention.

## References
1. Fincke R, et al. Cardiac power is the strongest hemodynamic correlate of mortality in cardiogenic shock: a report from the SHOCK trial registry. J Am Coll Cardiol. 2004;44(2):340-348.
2. Mendoza DD, et al. Cardiac power output normalized to body size and its prognostic value in cardiogenic shock. J Am Coll Cardiol. 2007;49(9):1041.
3. Reydel B, et al. Prognostic significance of cardiac power output in cardiogenic shock. Crit Care Med. 2004;32(1):283-288.
4. Oh JK, et al. Echo-Doppler evaluation of cardiac output in critically ill patients. In: Oh JK, Seward JB, Tajik AJ, eds. The Echo Manual. 3rd ed. Lippincott Williams & Wilkins; 2006.

## How to Run
bash
python "Cardiac Power Output (CPO)/scripts/main.py" --patient_id <PATIENT_ID>


Optional arguments for Fick method:
bash
python "Cardiac Power Output (CPO)/scripts/main.py" --patient_id <PATIENT_ID> --sao2 94 --svo2 48


Optional argument for clinician-estimated cardiac output (overrides echo/Fick methods):
bash
python "Cardiac Power Output (CPO)/scripts/main.py" --patient_id <PATIENT_ID> --estimated_co 3.2

