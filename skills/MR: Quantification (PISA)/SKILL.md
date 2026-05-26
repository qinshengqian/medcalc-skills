---
name: MR: Quantification (PISA)
description: Quantifies mitral regurgitation severity using the Proximal Isovelocity Surface Area (PISA) method, calculating Effective Regurgitant Orifice Area (EROA) and Regurgitant Volume (RVol). Also computes forward stroke volume, cardiac output, and cardiac index from LVOT measurements.
inputs:
  - name: pisa_radius
    type: float
    description: Proximal isovelocity hemispheric radius from the orifice (cm)
  - name: aliasing_velocity
    type: float
    description: Aliasing velocity at the radial distance r (cm/s)
  - name: mr_peak_velocity
    type: float
    description: Peak velocity of the MR jet by CW Doppler (cm/s)
  - name: mr_vti
    type: float
    description: Velocity-time integral of the MR jet by CW Doppler (cm)
  - name: lvot_diameter
    type: float
    description: LVOT diameter (cm)
  - name: lvot_vti
    type: float
    description: LVOT velocity-time integral (cm)
  - name: heart_rate
    type: integer
    description: Heart rate (bpm)
  - name: height_cm
    type: float
    description: Patient height in cm
  - name: weight_kg
    type: float
    description: Patient weight in kg
outputs:
  - name: flow_rate
    type: float
    description: Instantaneous regurgitant flow rate (mL/s)
  - name: eroa
    type: float
    description: Effective Regurgitant Orifice Area (cm²)
  - name: regurgitant_volume
    type: float
    description: Regurgitant volume per beat (mL/beat)
  - name: forward_sv
    type: float
    description: Forward stroke volume via LVOT (mL/beat)
  - name: cardiac_output
    type: float
    description: Forward cardiac output (L/min)
  - name: cardiac_index
    type: float
    description: Cardiac index (L/min/m²)
  - name: mr_severity
    type: string
    description: MR severity classification based on EROA and RVol
---

# MR: Quantification (PISA)

## Description
The PISA (Proximal Isovelocity Surface Area) method quantifies mitral regurgitation (MR) severity using the principle of conservation of flow and the continuity equation. It is considered the best method for quantifying the Effective Regurgitant Orifice Area (EROA) and regurgitant volume of MR, especially useful for eccentric jets where visual assessment can be misleading.

## Clinical Use Case
This calculator is used when echocardiographic evaluation reveals mitral regurgitation and objective quantification is needed, particularly:
- Eccentric MR jets where visual estimation is unreliable
- Flail leaflet with complex regurgitant geometry
- Pre-surgical decision-making requiring precise MR quantification
- Discrepancy between visual assessment and clinical presentation

## Calculation Steps

### Step 1: Calculate Instantaneous Regurgitant Flow Rate
Flow Rate (Q) = 2 × π × r² × Va

Where:
- r = PISA radius (cm)
- Va = Aliasing velocity (cm/s)

### Step 2: Calculate Effective Regurgitant Orifice Area (EROA)
EROA = Q / Vmax_MR

Where:
- Q = Instantaneous regurgitant flow rate (mL/s)
- Vmax_MR = Peak MR jet velocity (cm/s)

### Step 3: Calculate Regurgitant Volume (RVol)
RVol = EROA × VTI_MR

Where:
- EROA = Effective Regurgitant Orifice Area (cm²)
- VTI_MR = MR jet velocity-time integral (cm)

### Step 4: Calculate Forward Stroke Volume and Cardiac Output
- LVOT Area = π × (LVOT diameter / 2)²
- Forward SV = LVOT Area × LVOT VTI
- Cardiac Output = (Forward SV × HR) / 1000
- BSA (Du Bois) = 0.007184 × Height^0.725 × Weight^0.425
- Cardiac Index = CO / BSA

### Step 5: Classify MR Severity

| Parameter | Mild | Moderate | Severe |
|-----------|------|----------|--------|
| EROA (cm²) | <0.20 | 0.20–0.39 | ≥0.40 |
| RVol (mL/beat) | <30 | 30–59 | ≥60 |

Note: For flail leaflet, EROA ≥0.20 cm² and RVol ≥30 mL/beat already indicate severe MR due to the specific lesion.

## Interpretation
- **EROA ≥ 0.40 cm²** and **RVol ≥ 60 mL/beat**: Definite severe MR
- **EROA 0.20–0.39 cm²** or **RVol 30–59 mL/beat**: May indicate severe MR in the context of flail leaflet
- **Low forward SV** and **reduced CI** (<2.2 L/min/m²) support hemodynamic compromise from severe MR
- Eccentric jets with flail segments typically warrant lower thresholds for severe classification

## References
1. Bonow RO, Carabello BA et al. ACC/AHA 2006 guidelines for the management of patients with valvular heart disease. Circulation. 2006;114(5):e84-231.
2. Zoghbi WA et al. Recommendations for evaluation of the severity of native valvular regurgitation with two-dimensional Doppler echocardiography. JASE. 2003;16(7):777-802.
3. Enriquez-Sarano M et al. Effective mitral regurgitant orifice area: clinical use and pitfalls of the proximal isovelocity surface area method. JACC. 1995;25(3):703-9.
4. Lancellotti P et al. Recommendations for noninvasive evaluation of native valvular regurgitation. Eur Heart J Cardiovasc Imaging. 2013;14(7):611-44.

## How to Run
bash
python "MR: Quantification (PISA)/scripts/main.py" --patient_id <PATIENT_ID>
