---
name: Vancomycin Dosing Based on eGFR (creatinine-cystatin C)
description: Selects appropriate initial vancomycin dose and interval based on eGFR, using CKD-EPI creatinine-cystatin C for adults and neonatal-specific equations (Schwartz bedside + Dharnidharka cystatin C) for neonates, providing more accurate renal function assessment than creatinine alone.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR for demographics, labs, and vitals
outputs:
  - name: eGFR_CrCys
    type: float
    description: Estimated GFR using appropriate equation for age (CKD-EPI Cr-CysC for adults, Schwartz/Dharnidharka for neonates) in mL/min/1.73m²
  - name: eGFR_category
    type: string
    description: Renal function category based on eGFR
  - name: loading_dose_mg
    type: integer
    description: Recommended vancomycin loading dose in mg (adults only)
  - name: maintenance_dose_mg
    type: float
    description: Recommended vancomycin maintenance dose in mg
  - name: dosing_interval
    type: string
    description: Recommended dosing interval
  - name: target_trough
    type: string
    description: Target trough concentration range
---

# Vancomycin Dosing Based on eGFR (creatinine-cystatin C)

## Description
This calculator determines appropriate initial vancomycin dosing (loading dose, maintenance dose, and interval) based on eGFR calculated using both creatinine and cystatin C. Using both biomarkers provides a more accurate estimate of renal function than creatinine alone, which is especially important in patients with muscle wasting, obesity, or fluctuating renal function. This approach has been shown to better predict vancomycin trough concentrations than clinical judgment with creatinine-only estimates.

## Clinical Use Case
- Selecting initial vancomycin dose and interval for patients with available creatinine and cystatin C values
- **Adults (≥18 years)**: CKD-EPI creatinine-cystatin C eGFR used; particularly useful where creatinine-only estimates may be unreliable (obesity, muscle wasting, elderly, CKD)
- **Pediatric (28 days to <18 years)**: Uses Schwartz bedside equation (k=0.413 for ≥1 year) combined with Dharnidharka cystatin C equation; average of both used for dosing decisions; especially useful in obese children where creatinine may overestimate GFR
- **Neonates (<28 days)**: Uses neonatal-specific eGFR equations (Schwartz bedside + Dharnidharka cystatin C) and neonatal vancomycin dosing protocols based on postnatal age, gestational age, and renal function
- NOT for patients who are dialysis-dependent or have rapidly changing renal function (AKI)

## Calculation Steps

### For Adults (≥18 years)

#### Step 1: Calculate CKD-EPI Creatinine-Cystatin C eGFR (2021 Equation)
Using the 2021 CKD-EPI Cr-CysC equation (race-free):
- κ = 0.7 (female) or 0.9 (male)
- α = -0.219 (female) or -0.144 (male)
- eGFR = 135 × min(Scr/κ, 1)^α × max(Scr/κ, 1)^(-0.601) × min(Scys/0.8, 1)^(-0.319) × max(Scys/0.8, 1)^(-0.666) × 0.9961^Age × 0.963 (if female)

#### Step 2: Determine Vancomycin Dosing Based on eGFR (Frazee Protocol)
| eGFR (mL/min/1.73m²) | Maintenance Dose | Interval |
|----------------------|------------------|----------|
| ≥60                  | 15-20 mg/kg      | Every 8-12 hours |
| 50-59                | 15-20 mg/kg      | Every 12 hours |
| 30-49                | 10-15 mg/kg      | Every 12 hours |
| 15-29                | 10 mg/kg         | Every 24 hours |
| <15                  | 7.5 mg/kg        | Redose based on trough |

#### Step 3: Loading Dose
- Recommended 25-30 mg/kg for serious infections (target trough 15-20 mg/L)
- Infuse over 2.5 hours to minimize Red Man Syndrome risk
- Loading dose is independent of renal function

### For Pediatric Patients (28 days to <18 years)

#### Step 1: Calculate eGFR Using Two Pediatric Equations

**Schwartz Bedside Equation (k=0.413 for children ≥1 year):**
- eGFR = (0.413 × height_cm) / Scr

**Dharnidharka Cystatin C Equation:**
- eGFR = 76.7 × Scys^(-1.17)

**Average eGFR** = (Schwartz + Dharnidharka) / 2

Using both equations captures the discrepancy between creatinine-based and cystatin C-based estimates. In obese children, creatinine may overestimate GFR due to increased muscle mass or hyperfiltration, while cystatin C may better reflect true GFR.

#### Step 2: Determine Vancomycin Dosing Based on Average eGFR (Pediatric)
| Average eGFR (mL/min/1.73m²) | Maintenance Dose | Interval |
|-------------------------------|------------------|----------|
| ≥60                           | 15 mg/kg         | Every 6 hours (q6h) |
| 40-59                         | 15 mg/kg         | Every 8 hours (q8h) |
| 30-39                         | 15 mg/kg         | Every 12 hours (q12h) |
| 15-29                         | 10 mg/kg         | Every 24 hours (q24h) |
| <15                           | 10 mg/kg         | Redose based on trough |

#### Step 3: Loading Dose
- Recommended 25-30 mg/kg for severe infections (e.g., sepsis)
- Loading dose is independent of renal function
- Target trough: 10-15 mcg/mL for pediatric sepsis

### For Neonates (PNA ≤ 90 days)

#### Step 1: Assess Renal Function
CKD-EPI equation is NOT validated for neonates. Instead, renal function is assessed using:
- Serum creatinine (normal neonatal range: 0.2-0.8 mg/dL)
- Cystatin C (normal neonatal range: 0.6-2.0 mg/L)
- Renal impairment defined as: Scr > 0.8 mg/dL OR CysC > 2.0 mg/L

CKD-EPI eGFR is calculated for reference only (not used for dosing decisions).

#### Step 2: Determine Vancomycin Dosing Based on GA, PNA, and Renal Function

**Late-Preterm Neonates (GA 30-36 weeks):**
| Postnatal Age | Dose | Interval |
|---------------|------|----------|
| 0-7 days      | 15 mg/kg | Every 12 hours (q12h) |
| 8-30 days     | 15 mg/kg | Every 8 hours (q8h) |
| > 30 days     | 15 mg/kg | Every 6 hours (q6h) |

**Term Neonates (GA ≥ 37 weeks):**
| Postnatal Age | Dose | Interval |
|---------------|------|----------|
| 0-7 days      | 15 mg/kg | Every 12 hours (q12h) |
| 8-30 days     | 15 mg/kg | Every 8 hours (q8h) |
| > 30 days     | 15 mg/kg | Every 6 hours (q6h) |

**Extremely Preterm Neonates (GA < 30 weeks):**
| Postnatal Age | Dose | Interval |
|---------------|------|----------|
| 0-14 days     | 15 mg/kg | Every 18 hours (q18h) |
| 15-30 days    | 15 mg/kg | Every 12 hours (q12h) |
| 31-60 days    | 15 mg/kg | Every 8 hours (q8h) |
| > 60 days     | 15 mg/kg | Every 6 hours (q6h) |

**Renal Impairment Adjustment:** If Scr > 0.8 mg/dL or CysC > 2.0 mg/L, extend interval by one step.

#### Step 3: Loading Dose
- 20 mg/kg for suspected neonatal sepsis
- Infuse at ≤ 10 mg/kg/hour over 60 minutes to minimize Red Man Syndrome
- Loading dose is independent of renal function

**Target Trough:** 10-15 mcg/mL for neonatal sepsis
- Trough levels should be obtained before the 4th dose (steady state)
- Monitor serum creatinine and BUN daily

## Interpretation

### Adults
- **eGFR ≥60**: Normal or mildly decreased; standard dosing appropriate
- **eGFR 40-59**: Moderately decreased; dose adjustment needed, interval extension
- **eGFR 30-39**: Moderately-severely decreased; reduced dose, extended interval
- **eGFR 20-29**: Severely decreased; reduced dose, daily dosing only
- **eGFR <20**: Kidney failure; minimal dosing with close monitoring

### Pediatric (28 days to <18 years)
- **Average eGFR ≥90**: Normal for age (for adolescents); standard dosing
- **Average eGFR 60-89**: Mildly to moderately decreased; standard dosing with close monitoring
- **Average eGFR 40-59**: Moderately decreased; extended interval (q8h)
- **Average eGFR 30-39**: Moderately-severely decreased; extended interval (q12h)
- **Average eGFR <30**: Severely decreased; daily dosing or redose based on trough
- **Key consideration**: Discrepancy between Schwartz (creatinine) and Dharnidharka (cystatin C) eGFR may indicate obesity-related creatinine overestimation of GFR; the average provides a more balanced estimate

### Neonates
- Dosing based on GA and PNA rather than eGFR (CKD-EPI not validated in this population)
- Normal neonatal Scr: 0.2-0.8 mg/dL; CysC: 0.6-2.0 mg/L
- Creatinine in first days of life reflects maternal levels; may take 7-10 days to reach neonatal baseline
- Renal impairment: Scr > 0.8 mg/dL or CysC > 2.0 mg/L → extend dosing interval
- Late-preterm neonates (35-36 weeks) require closer trough monitoring due to immature renal clearance

Monitor trough levels before the 4th dose. Reassess renal function frequently, especially in patients with CKD or changing clinical status.

## How to Run
bash
python "Vancomycin Dosing Based on eGFR (creatinine-cystatin C)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Frazee E, et al. Cystatin C-Guided Vancomycin Dosing in Critically Ill Patients: A Quality Improvement Project. Am J Kidney Dis. 2017;69(5):658-666.
2. Frazee EN, et al. Serum cystatin C predicts vancomycin trough levels better than serum creatinine in hospitalized patients. Crit Care. 2014;18(3):R110.
3. Inker LA, et al. Estimating Glomerular Filtration Rate from Serum Creatinine and Cystatin C. N Engl J Med. 2012;367:2299-2307.
4. Dharnidharka VR, et al. Cystatin C is superior to serum creatinine as a marker of GFR in children. Pediatr Nephrol. 2002;17(11):981-986.
5. Schwartz GJ, et al. New equations to estimate GFR in children with CKD. J Am Soc Nephrol. 2009;20(3):629-637.
6. Giannoni E, et al. Vancomycin dosing in neonates: review of the current evidence. Curr Opin Pediatr. 2023;35(2):181-189.