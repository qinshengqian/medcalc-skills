---
name: Myocardial Performance Index (CO and ET)
description: Calculates the Myocardial Performance Index (Tei Index) from Doppler-derived time intervals (valve closure-to-opening interval and LV ejection time) and estimates cardiac output to assess ventricular function and hemodynamic status.
inputs:
  - name: valve_closure_to_opening_interval_ms
    type: float
    description: Doppler-derived interval from valve closure to opening (ICT + IRT + ET) in milliseconds
  - name: lv_ejection_time_ms
    type: float
    description: LV ejection time measured by Doppler in milliseconds
  - name: heart_rate_bpm
    type: float
    description: Heart rate in beats per minute
  - name: estimated_co_l_min
    type: float
    description: Estimated cardiac output from echocardiogram in L/min (if available)
outputs:
  - name: tei_index
    type: float
    description: Myocardial Performance Index (Tei Index), normal < 0.55 for LV
  - name: ict_plus_irt_ms
    type: float
    description: Isovolumic contraction time plus isovolumic relaxation time in ms
  - name: cardiac_output
    type: float
    description: Estimated cardiac output in L/min
---

# Myocardial Performance Index (CO and ET)

## Description
The Myocardial Performance Index (MPI), also known as the Tei Index, is a Doppler echocardiographic measure of combined systolic and diastolic ventricular function. It is calculated from the time interval between valve closure and opening (which includes isovolumic contraction time [ICT], ejection time [ET], and isovolumic relaxation time [IRT]) and the LV ejection time.

## Clinical Use Case
This calculator is used in the setting of acute cardiac compromise (e.g., cardiogenic shock, acute coronary syndrome with heart failure) to:
- Quantify the degree of ventricular dysfunction
- Estimate cardiac output for hemodynamic assessment
- Guide decisions regarding the need for hemodynamic support (vasopressors, inotropes, mechanical circulatory support)
- Serve as a prognostic indicator in critically ill cardiac patients

## Calculation Steps
1. **Obtain Doppler intervals from echocardiogram:**
   - a = Valve closure-to-opening interval (ms) = ICT + IRT + ET
   - b = LV ejection time (ms) = ET

2. **Calculate isovolumic time:** ICT + IRT = a - b

3. **Calculate Tei Index (MPI):** Tei Index = (a - b) / b

4. **Report estimated cardiac output** from echocardiographic measurements

## Interpretation

### Tei Index (MPI)
| Range | Interpretation |
|-------|---------------|
| < 0.40 | Normal LV function |
| 0.40 - 0.55 | Mildly impaired |
| 0.55 - 0.70 | Moderately impaired |
| > 0.70 | Severely impaired |
| > 1.0 | Very severely impaired; consistent with cardiogenic shock physiology |

### Cardiac Output
| Range | Interpretation |
|-------|---------------|
| 4.0 - 8.0 L/min | Normal |
| 2.5 - 4.0 L/min | Low-normal / mildly reduced |
| 2.0 - 2.5 L/min | Moderately reduced |
| < 2.0 L/min | Severely reduced; cardiogenic shock territory |

## How to Run
bash
python Myocardial Performance Index (CO and ET)/scripts/main.py --patient_id <PATIENT_ID>


## References
- Tei C, et al. J Am Coll Cardiol 1995;26:1352-1358
- Lakoumentas JA, et al. Echocardiography 2005;22:403-411
- Bruch C, et al. J Am Soc Echocardiogr 2004;17:568-574