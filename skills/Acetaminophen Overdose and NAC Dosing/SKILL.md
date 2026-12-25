---
name: Acetaminophen Overdose and NAC Dosing
description: Evaluates acetaminophen toxicity using the Rumack-Matthew nomogram and calculates IV NAC dosing based on dosing weight
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR for acetaminophen level, timing, weight, height, and LFTs
outputs:
  - name: nomogram_result
    type: string
    description: Whether the acetaminophen level is above or below the treatment line on the Rumack-Matthew nomogram
  - name: nac_indicated
    type: boolean
    description: Whether NAC treatment is indicated based on nomogram or clinical criteria
  - name: dosing_weight_kg
    type: float
    description: Weight in kg to use for NAC dosing (IBW for obese or edematous patients, actual weight otherwise)
  - name: loading_dose_mg
    type: integer
    description: NAC loading dose in mg (150 mg/kg)
  - name: maintenance_dose_1_mg
    type: integer
    description: NAC first maintenance dose in mg (50 mg/kg)
  - name: maintenance_dose_2_mg
    type: integer
    description: NAC second maintenance dose in mg (100 mg/kg)
---

# Acetaminophen Overdose and NAC Dosing

## Description
This calculator evaluates whether a patient's serum acetaminophen level meets criteria for toxicity using the Rumack-Matthew nomogram, and if so, calculates the complete IV N-acetylcysteine (NAC) dosing regimen. It accounts for pediatric obesity and edema by using ideal body weight (IBW) for dosing when appropriate.

## Clinical Use Case
- Emergency evaluation of suspected acetaminophen overdose
- Determining whether NAC treatment is indicated based on timed serum acetaminophen levels
- Calculating weight-based NAC dosing for pediatric and adult patients
- Adjusting dosing weight for obese or edematous patients to avoid over- or under-dosing
- Evaluating chronic/repeated acetaminophen ingestion when nomogram may not apply

## Calculation Steps

### Step 1: Determine Dosing Weight
- **Pediatric patients (height < 152 cm):** The Devine IBW formula is not valid for children/neonates; always use actual body weight for dosing
- **Adult patients (height >= 152 cm):**
  - Calculate IBW: For females = 45.5 + 0.91 x (height_cm - 152.4); For males = 50.0 + 0.91 x (height_cm - 152.4)
  - If patient is PK obese (actual weight > 130% of IBW), use IBW for NAC dosing
  - If patient has edema/fluid shifts making actual weight unreliable, use IBW for dosing
  - Otherwise, use actual body weight

### Step 2: Evaluate Toxicity Using the Rumack-Matthew Nomogram
- The treatment line connects 150 ug/mL at 4 hours to 4.7 ug/mL at 24 hours on a semi-log plot
- At 4 hours: treatment threshold = 150 ug/mL
- At 4.5 hours: treatment threshold = 125 ug/mL
- At 8 hours: treatment threshold = 75 ug/mL
- The threshold at any time t (4-24 hours) can be estimated: threshold = 150 x 0.5^((t-4)/4) ug/mL
- If acetaminophen level is above the treatment line, NAC is indicated

### Step 3: Calculate IV NAC Dosing (3-step regimen, total 300 mg/kg over 21 hours)
- **Loading dose (Step 1):** 150 mg/kg IV over 60 minutes
- **First maintenance (Step 2):** 50 mg/kg IV over 4 hours
- **Second maintenance (Step 3):** 100 mg/kg IV over 16 hours

**Diluent volumes:**
- **Adults (>20 kg):** 200 mL D5W, 500 mL D5W, 1000 mL D5W respectively
- **Pediatrics (≤20 kg):** Use concentrated solutions to avoid fluid overload:
  - Loading: 3 mg/mL concentration
  - First maintenance: 3 mg/mL concentration
  - Second maintenance: 6 mg/mL concentration

### Special Considerations
- **Unknown ingestion time:** NAC indicated if detectable acetaminophen level AND abnormal AST/ALT
- **Extended-release formulations:** Repeat level at 6-7 hours if initial level below treatment line
- **Chronic ingestion:** NAC indicated if detectable level AND abnormal transaminases. If labs are pending with clinical concern for chronic toxicity, start NAC pending results.
- **Edema/fluid shifts:** Use IBW for dosing when actual weight may be unreliable due to fluid overload

## Interpretation
- If NAC is indicated, initiate within 8 hours of ingestion for maximal efficacy
- NAC is nearly 100% effective when started within 8 hours
- Monitor serial LFTs (AST, ALT, INR) during and after NAC therapy
- Anaphylactoid reactions possible with IV NAC (more common with loading dose)

## References
- Rumack BH, Matthew H. Acetaminophen poisoning and toxicity. Pediatrics. 1975;55(6):871-876.
- MDCalc: Acetaminophen Overdose and NAC Dosing. https://www.mdcalc.com/calc/568/acetaminophen-overdose-nac-dosing
- Daly FF, et al. Guidelines for the management of paracetamol poisoning in Australia and New Zealand. Med J Aust. 2008.

## How to Run
bash
python "Acetaminophen Overdose and NAC Dosing/scripts/main.py" --patient_id <PATIENT_ID>
