---
name: Forrester HF Class
description: Classifies acute heart failure patients into 4 hemodynamic profiles (Warm-Dry, Warm-Wet, Cold-Dry, Cold-Wet) based on PCWP and Cardiac Index thresholds, as originally described by Forrester et al. in 1976.
inputs:
  - name: pcwp
    type: float
    description: Pulmonary Capillary Wedge Pressure in mmHg (threshold 18 mmHg)
  - name: cardiac_index
    type: float
    description: Cardiac Index in L/min/m² (threshold 2.2 L/min/m²)
outputs:
  - name: forrester_class
    type: string
    description: Forrester hemodynamic class (I, II, III, or IV)
  - name: clinical_profile
    type: string
    description: Clinical profile description (Warm-Dry, Warm-Wet, Cold-Dry, Cold-Wet)
  - name: congestion_status
    type: string
    description: Whether patient is congested (Wet) or not (Dry) based on PCWP
  - name: perfusion_status
    type: string
    description: Whether patient has adequate (Warm) or inadequate (Cold) perfusion based on CI
---

# Forrester HF Class

## Description
The Forrester classification is a hemodynamic profiling system for acute heart failure that categorizes patients into four subsets based on two key invasive hemodynamic parameters: Pulmonary Capillary Wedge Pressure (PCWP) and Cardiac Index (CI). It was originally described by Forrester et al. in 1976 based on data from patients with acute myocardial infarction.

## Clinical Use Case
Used in the CICU/ICU setting for patients with acute heart failure or post-MI hemodynamic compromise to:
- Rapidly characterize the dominant hemodynamic derangement
- Guide therapy (diuretics/vasodilators for congestion, inotropes/pressors for hypoperfusion)
- Estimate prognosis (Class IV carries the highest mortality)

## Calculation Steps
1. Obtain PCWP from right heart catheterization (threshold: 18 mmHg)
2. Obtain Cardiac Index from thermodilution or Fick method (threshold: 2.2 L/min/m²)
3. Classify based on both thresholds:
   - **Class I** (Warm-Dry): PCWP ≤ 18 mmHg AND CI > 2.2 L/min/m² — Normal hemodynamics
   - **Class II** (Warm-Wet): PCWP > 18 mmHg AND CI > 2.2 L/min/m² — Congestion without hypoperfusion
   - **Class III** (Cold-Dry): PCWP ≤ 18 mmHg AND CI ≤ 2.2 L/min/m² — Hypoperfusion without congestion
   - **Class IV** (Cold-Wet): PCWP > 18 mmHg AND CI ≤ 2.2 L/min/m² — Both congestion and hypoperfusion (worst prognosis)

## Interpretation
| Class | PCWP | CI | Profile | Clinical Significance | Mortality (original cohort) |
|-------|------|----|---------|----------------------|---------------------------|
| I | ≤18 | >2.2 | Warm-Dry | Compensated, no congestion or hypoperfusion | ~3% |
| II | >18 | >2.2 | Warm-Wet | Congested but adequate forward flow; diuretics/vasodilators | ~9% |
| III | ≤18 | ≤2.2 | Cold-Dry | Hypoperfused without congestion; inotropes/fluids | ~23% |
| IV | >18 | ≤2.2 | Cold-Wet | Both congested and hypoperfused; worst prognosis; inotropes + diuretics ± mechanical support | ~51% |

## References
- Forrester JS, Diamond G, Chatterjee K, Swan HJ. Medical therapy of acute myocardial infarction by application of hemodynamic subsets. N Engl J Med. 1976;295(25):1356-1362.
- Forrester JS, Diamond GA, Swan HJ. Correlative classification of clinical and hemodynamic function after acute myocardial infarction. Am J Cardiol. 1977;39(2):137-145.

## How to Run
bash
python Forrester\ HF\ Class/scripts/main.py --patient_id <PATIENT_ID>
