---
name: Stevenson HF Class
description: Classifies acute heart failure patients into hemodynamic profiles (Warm-Wet, Warm-Dry, Cold-Wet, Cold-Dry) based on clinical and echocardiographic evidence of congestion and perfusion status.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: congestion_status
    type: string
    description: Whether the patient is 'Wet' (evidence of congestion) or 'Dry' (no congestion)
  - name: perfusion_status
    type: string
    description: Whether the patient is 'Warm' (adequate perfusion) or 'Cold' (low perfusion)
  - name: stevenson_profile
    type: string
    description: The Stevenson HF profile - one of 'Profile A (Warm-Dry)', 'Profile B (Warm-Wet)', 'Profile C (Cold-Wet)', 'Profile L (Cold-Dry)'
---

# Stevenson HF Class (Nohria-Stevenson Classification)

## Description
The Stevenson HF classification (also known as the Nohria-Stevenson profile) categorizes heart failure patients into four hemodynamic profiles based on two clinical axes: congestion status and perfusion status. This bedside classification helps guide management decisions regarding diuretics, vasodilators, and inotropes.

## Clinical Use Case
Used in the emergency department or inpatient setting to rapidly classify acute decompensated heart failure patients by hemodynamic profile to guide treatment:
- **Profile A (Warm-Dry)**: Adequate perfusion, no congestion — monitor and optimize oral therapy
- **Profile B (Warm-Wet)**: Adequate perfusion, with congestion — diuretics ± vasodilators
- **Profile C (Cold-Wet)**: Low perfusion, with congestion — inotropes/vasopressors + diuretics
- **Profile L (Cold-Dry)**: Low perfusion, no congestion — cautious fluid challenge, inotropes

## Calculation Steps

### Step 1: Assess Congestion (Wet vs Dry)
Determine if the patient has evidence of volume overload. The patient is classified as **Wet** if ANY of the following are present:

**Clinical signs of congestion:**
- Orthopnea (≥2 pillows)
- Paroxysmal nocturnal dyspnea
- Elevated jugular venous pressure (JVP >8 cm H₂O)
- Rales/crackles on pulmonary auscultation
- Peripheral edema (≥1+ bilateral)
- Hepatojugular reflux
- S3 gallop

**Echocardiographic/Diagnostic signs of congestion:**
- E/e' >14 (suggesting elevated LV filling pressures)
- IVC dilation (>2.1 cm) with <50% respiratory collapse
- Elevated PASP (>35 mmHg)
- Pleural effusion on imaging

If none of these are present, the patient is classified as **Dry**.

### Step 2: Assess Perfusion (Warm vs Cold)
Determine if the patient has adequate end-organ perfusion. The patient is classified as **Cold** if ANY of the following are present:

**Clinical signs of hypoperfusion:**
- Cool/cold extremities
- Systolic blood pressure <90 mmHg
- Narrow pulse pressure (<25% of SBP)
- Altered mental status (confusion, lethargy)
- Oliguria (<0.5 mL/kg/hr)

**Echocardiographic signs of low output:**
- Cardiac index <2.2 L/min/m²
- Low stroke volume (<35 mL)

If none of these are present, the patient is classified as **Warm**.

### Step 3: Assign Stevenson Profile
- Warm + Dry = **Profile A**
- Warm + Wet = **Profile B**
- Cold + Wet = **Profile C**
- Cold + Dry = **Profile L**

## Interpretation
| Profile | Congestion | Perfusion | Prevalence | 1-Year Mortality | Management |
|---------|-----------|-----------|-----------|-----------------|-------------|
| A | Dry | Warm | ~25% | ~7% | Optimize oral HF therapy |
| B | Wet | Warm | ~45% | ~11% | Diuretics ± vasodilators |
| C | Wet | Cold | ~20% | ~20% | Inotropes/vasopressors + diuretics |
| L | Dry | Cold | ~10% | ~14% | Cautious fluids, inotropes |

## References
1. Nohria A, Tsang SW, Fang JC, et al. Clinical assessment identifies hemodynamic profiles that predict outcomes in patients admitted with heart failure. J Am Coll Cardiol. 2003;41(10):1797-1804.
2. Stevenson LW. Design of therapy for advanced heart failure. Eur J Heart Fail. 2005;7(3):323-331.

## How to Run
bash
python "Stevenson HF Class/scripts/main.py" --patient_id <PATIENT_ID>
