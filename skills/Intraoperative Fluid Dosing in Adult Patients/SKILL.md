---
name: Intraoperative Fluid Dosing in Adult Patients
description: Calculates base hourly fluid requirement, NPO fluid deficit, and intraoperative fluid dosing based on surgical severity for adult patients weighing ≥20 kg.
inputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms (≥20 kg). If --use_ibw is set, Ideal Body Weight is calculated from height/sex via Devine formula and used instead.
  - name: npo_hours
    type: float
    description: Duration of NPO (nothing by mouth) status in hours prior to surgery
  - name: surgical_severity
    type: string
    description: Estimated severity of tissue trauma - Minimal (e.g., hernia repair, laparoscopy), Moderate (e.g., open cholecystectomy), or Severe (e.g., bowel resection, damage-control surgery)
  - name: use_ibw
    type: boolean
    description: If true, use Ideal Body Weight (Devine formula) instead of actual weight. Recommended for obese patients to avoid fluid overestimation.
outputs:
  - name: maintenance_rate_ml_hr
    type: float
    description: Base hourly maintenance fluid rate calculated using the 4-2-1 rule (mL/hr)
  - name: npo_deficit_ml
    type: float
    description: Total fluid deficit from NPO fasting period (mL)
  - name: surgical_stress_rate_ml_hr
    type: float
    description: Additional hourly fluid requirement based on surgical severity (mL/hr)
  - name: total_hourly_rate_ml_hr
    type: float
    description: Total hourly intraoperative fluid requirement combining maintenance and surgical stress (mL/hr)
  - name: weight_used
    type: string
    description: Indicates whether Actual Body Weight or Ideal Body Weight was used for calculations
  - name: ibw_kg
    type: float
    description: Ideal Body Weight in kg (only present if --use_ibw flag is set)
---

# Intraoperative Fluid Dosing in Adult Patients

## Description
This calculator provides intraoperative fluid dosing recommendations for adult surgical patients weighing ≥20 kg. It calculates the base hourly maintenance fluid requirement using the 4-2-1 rule, estimates the preoperative fluid deficit from NPO fasting, and adds surgical stress-adjusted fluid requirements based on the severity of tissue trauma.

## Clinical Use Case
Use in patients undergoing surgery who weigh ≥20 kg and do not have conditions that could otherwise result in fluid overload such as heart failure, COPD, or kidney failure on dialysis. This calculator is particularly useful for:
- Planning intraoperative fluid management
- Estimating NPO fluid deficits before surgery
- Adjusting fluid rates based on surgical complexity
- Guiding resuscitation in trauma patients undergoing emergent surgery

## Calculation Steps

### Step 1: Base Hourly Maintenance (4-2-1 Rule)
- 4 mL/kg/hr for the first 10 kg of body weight
- 2 mL/kg/hr for the next 10 kg (10–20 kg)
- 1 mL/kg/hr for each kg above 20 kg

**Formula:**
- If weight ≤ 10 kg: Rate = 4 × weight
- If 10 < weight ≤ 20 kg: Rate = 40 + 2 × (weight − 10)
- If weight > 20 kg: Rate = 40 + 20 + 1 × (weight − 20) = 60 + (weight − 20)

### Step 2: NPO Fluid Deficit
- Deficit = Maintenance Rate × NPO Hours
- Replace 50% of deficit in the first hour, then 25% in each of the next two hours (standard clinical practice)

### Step 3: Surgical Stress Adjustment
- **Minimal** (e.g., hernia repair, laparoscopy): 2 mL/kg/hr additional
- **Moderate** (e.g., open cholecystectomy, appendectomy): 4 mL/kg/hr additional
- **Severe** (e.g., bowel resection, damage-control surgery): 4 mL/kg/hr additional

### Step 4: Total Hourly Intraoperative Fluid Rate
- Total = Base Maintenance Rate + Surgical Stress Rate
- NPO deficit replacement is given in addition to the total hourly rate during the first 1–3 hours

## Interpretation

| Component | Meaning |
|-----------|--------|
| Maintenance Rate | Baseline fluid requirement to replace insensible losses and maintain euvolemia |
| NPO Deficit | Cumulative fluid loss from preoperative fasting that must be replaced |
| Surgical Stress Rate | Additional fluid required due to third-spacing and surgical tissue trauma |
| Total Hourly Rate | Combined maintenance + surgical stress rate for ongoing intraoperative infusion |

### Clinical Reminders
- Monitor urine output (target ≥0.5 mL/kg/hr with Foley catheter to assess tissue perfusion)
- In hemorrhagic shock, prioritize blood products (MTP) over crystalloid; use crystalloid only as a bridge
- Consider balanced crystalloids (e.g., Plasmalyte, Lactated Ringer's) to reduce hyperchloremic acidosis risk
- In patients with ongoing hemorrhage, limit crystalloid to avoid dilutional coagulopathy
- Adjust rates dynamically based on hemodynamic response, lactate/base excess trends, and surgical field assessment

## References
- MDCalc: Intraoperative Fluid Dosing in Adult Patients (https://www.mdcalc.com/calc/4025/intraoperative-fluid-dosing-adult-patients)
- Holliday MA, Segar WE. The maintenance need for water in parenteral fluid therapy. Pediatrics. 1957;19(5):823-832.
- Miller RD, et al. Miller's Anesthesia. 9th ed. Elsevier; 2020.
- American Society of Anesthesiologists. Practice Guidelines for Perioperative Fluid Management. 2024.

## How to Run

### Using Actual Body Weight (default)
bash
python "Intraoperative Fluid Dosing in Adult Patients/scripts/main.py" --patient_id <PATIENT_ID>


### Using Ideal Body Weight (recommended for obese patients)
bash
python "Intraoperative Fluid Dosing in Adult Patients/scripts/main.py" --patient_id <PATIENT_ID> --use_ibw


The `--use_ibw` flag calculates Ideal Body Weight using the Devine formula from the patient's height and sex, which avoids overestimating fluid needs in obese patients and reduces the risk of dilutional coagulopathy.

The script will:
1. Query the EHR database for the patient's weight, height, sex, NPO duration, and surgical context
2. Calculate IBW (if --use_ibw flag is set), maintenance rate, NPO deficit, surgical stress rate, and total hourly rate
3. Output a structured JSON result with all calculated values, weight context, and clinical recommendations