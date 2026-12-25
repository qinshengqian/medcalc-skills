---
name: Self-Monitoring Blood Glucose (SMBG)
description: Determines the frequency and timing of blood glucose monitoring for patients with diabetes based on Diabetes Canada 2018 Clinical Practice Guidelines, incorporating diabetes type, diagnosis recency, A1c control, treatment regimen, acute illness, and BeAM value for nocturnal hypoglycemia risk.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
  - name: fasting_glucose
    type: float
    description: Fasting/pre-breakfast glucose from patient logbook (mg/dL), optional override
  - name: bedtime_glucose
    type: float
    description: Bedtime glucose from patient logbook (mg/dL), optional override
  - name: has_hypoglycemia
    type: boolean
    description: Whether patient reports symptomatic hypoglycemia episodes (CLI flag)
  - name: diabetes_type
    type: string
    description: Type of diabetes (Type 1 or Type 2), auto-detected from EHR
  - name: recent_diagnosis
    type: boolean
    description: Whether the patient was diagnosed with diabetes within the last 6 months
  - name: a1c_at_target
    type: boolean
    description: Whether the patient's A1c is typically at target (≤7.0%)
  - name: treatment
    type: string
    description: Current diabetes treatment regimen (e.g., Basal insulin, Insulin, Oral agents, Lifestyle), auto-detected from EHR
  - name: is_sick_or_on_steroids
    type: boolean
    description: Whether the patient is currently sick or starting a steroid drug
outputs:
  - name: monitoring_frequency
    type: string
    description: Recommended SMBG frequency and timing pattern
  - name: beam_value
    type: integer
    description: BeAM value (Fasting glucose - Bedtime glucose) in mg/dL, indicating nocturnal glucose change
  - name: additional_monitoring
    type: string
    description: Additional monitoring recommendations based on BeAM value and clinical context
  - name: smbg_plan
    type: string
    description: Combined SMBG recommendation including frequency and additional monitoring
---

# Self-Monitoring Blood Glucose (SMBG)

## Description
This calculator determines the appropriate frequency and timing of self-monitoring blood glucose (SMBG) for patients with diabetes, based on the Diabetes Canada 2018 Clinical Practice Guidelines. It considers multiple patient-specific factors including diabetes type, recency of diagnosis, A1c control status, treatment regimen, and acute illness status. Additionally, it calculates the BeAM value (Bedtime-to-Morning glucose difference) to assess nocturnal hypoglycemia risk and provides targeted monitoring recommendations.

## Clinical Use Case
Use this calculator when establishing or adjusting a patient's SMBG schedule, particularly when:
- Starting or adjusting insulin therapy
- Patient is experiencing hypoglycemia episodes
- A1c is above target
- Patient has recently been diagnosed with diabetes
- Patient is acutely ill or starting steroid therapy
- Evaluating nocturnal glucose patterns for hypoglycemia risk

## Calculation Steps

### Step 1: Determine Base Monitoring Frequency
Based on Diabetes Canada 2018 Guidelines:

**For Type 2 Diabetes on Basal Insulin:**
- If A1c at target (≤7.0%): At least 3-4 times weekly, including fasting and occasional post-meal tests
- If A1c above target:
  - Recent diagnosis or sick/on steroids: Multiple times daily (fasting, pre-meal, 2h post-meal, bedtime)
  - Established diagnosis: At least 3-4 times weekly, including fasting and post-meal tests

**For Type 2 Diabetes on Multiple Daily Injections of Insulin:**
- If A1c at target: At least 3-4 times weekly, alternating between fasting, pre-meal, and post-meal tests
- If A1c above target: Multiple times daily

**For Type 1 Diabetes:**
- Multiple times daily (fasting, pre-meal, post-meal, bedtime, overnight if hypoglycemia suspected)

### Step 2: Calculate BeAM Value
BeAM = Fasting (pre-breakfast) glucose - Bedtime glucose
- BeAM < -20 mg/dL: Significant overnight drop → Include overnight checks (2-3 AM) for nocturnal hypoglycemia
- BeAM > +20 mg/dL: Morning rise → Focus on post-meal spikes; consider 2h post-breakfast, lunch, dinner
- BeAM between -20 and +20 mg/dL: Stable overnight → Continue standard pattern

### Step 3: Integrate Hypoglycemia Risk
If patient has symptomatic hypoglycemia episodes, increase monitoring intensity and add cautionary notes about treatment intensification.

### Step 4: Combine Recommendations
Merge base monitoring frequency with BeAM-derived additional monitoring to produce the final SMBG plan.

## Interpretation
- **Multiple times daily**: Indicates need for intensive monitoring, typically when A1c is above target and patient is on insulin therapy with hypoglycemia risk
- **3-4 times weekly**: Less intensive monitoring appropriate when A1c is at target
- **Overnight checks**: Critical when BeAM value suggests significant nocturnal glucose drops, indicating risk of nocturnal hypoglycemia
- **Post-meal focus**: Important when BeAM value indicates morning rise, suggesting dawn phenomenon or inadequate basal coverage

## References
1. Berard LD, et al. Monitoring Glycemic Control. Canadian Journal of Diabetes 2018; 42 Suppl 1: S47-S53.
2. Diabetes Canada Clinical Practice Guidelines Expert Committee. Diabetes Canada 2018 Clinical Practice Guidelines for the Prevention and Management of Diabetes in Canada. Can J Diabetes 2018;42(Suppl 1):S1-S325.

## How to Run
bash
python "Self-Monitoring Blood Glucose (SMBG)/scripts/main.py" --patient_id <PATIENT_ID> [--fasting_glucose <VALUE>] [--bedtime_glucose <VALUE>] [--has_hypoglycemia] [--treatment <VALUE>]

### Arguments
- `--patient_id` (required): The unique patient identifier in the EHR database
- `--fasting_glucose` (optional): Fasting/pre-breakfast glucose from patient logbook (mg/dL)
- `--bedtime_glucose` (optional): Bedtime glucose from patient logbook (mg/dL)
- `--has_hypoglycemia` (optional flag): Whether patient reports symptomatic hypoglycemia episodes
- `--treatment` (optional): Override treatment regimen if not detected from EHR. Choices: `Basal insulin`, `Insulin`, `Oral agents`, `Lifestyle`

### Example
bash
python "Self-Monitoring Blood Glucose (SMBG)/scripts/main.py" --patient_id P000652 --fasting_glucose 125 --bedtime_glucose 185 --has_hypoglycemia
