---
name: Therapeutic Plasmapheresis Calculator
description: Calculates plasma volume, exchange volume, and replacement fluid requirements for therapeutic plasmapheresis based on patient weight, hematocrit, and clinical indication.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: hematocrit
    type: float
    description: Patient hematocrit as decimal (e.g., 0.30 for 30%). If unavailable, estimated from clinical context.
  - name: gender
    type: string
    description: Patient gender (male/female) for blood volume estimation
  - name: exchange_volumes
    type: float
    description: Number of plasma volumes to exchange (typically 1.0-1.5)
outputs:
  - name: estimated_plasma_volume_ml
    type: float
    description: Estimated plasma volume in mL
  - name: total_exchange_volume_ml
    type: float
    description: Total exchange volume in mL
  - name: replacement_fluid_ml
    type: float
    description: Total replacement fluid volume in mL
  - name: ffp_units_needed
    type: float
    description: Estimated FFP units needed if using FFP as replacement
  - name: albumin_5_percent_ml
    type: float
    description: Volume of 5% albumin needed if using albumin as replacement
---

# Therapeutic Plasmapheresis Calculator

## Description
Calculates plasma volume, recommended exchange volume, and replacement fluid requirements for therapeutic plasmapheresis (TPE). The calculator uses patient weight, hematocrit, and gender to estimate plasma volume and then determines appropriate exchange parameters.

## Clinical Use Case
Used when planning therapeutic plasmapheresis for conditions such as:
- Thrombotic thrombocytopenic purpura (TTP)
- Guillain-Barré syndrome
- Myasthenia gravis
- DIC with consumption coagulopathy requiring plasma exchange
- Autoimmune disorders requiring antibody removal
- Hyperviscosity syndromes

## Calculation Steps

### 1. Estimate Total Blood Volume (TBV)
- Males: TBV = 70 mL/kg × weight (kg)
- Females: TBV = 65 mL/kg × weight (kg)

### 2. Calculate Plasma Volume (PV)
- PV = TBV × (1 - Hct)
- If Hct unavailable, estimate PV ≈ 40 mL/kg (males) or 38 mL/kg (females)
- Alternative: PV = weight (kg) × (1 - Hct) × blood_volume_factor

### 3. Determine Exchange Volume
- Standard: 1.0–1.5 plasma volumes per session
- 1.0 PV removes ~63% of plasma constituent
- 1.5 PV removes ~78% of plasma constituent
- 2.0 PV removes ~86% of plasma constituent

### 4. Replacement Fluid Calculation
- Total replacement = exchange volume
- Distribution depends on indication:
  - TTP/HUS: 100% FFP (provides ADAMTS13)
  - Autoimmune: Albumin 5% (70-100%) ± FFP
  - DIC with coagulopathy: Albumin 5% + FFP (to replace consumed factors)
  - Mixed: Typically 50:50 albumin:FFP
- FFP: ~250 mL per unit
- Albumin 5%: comes in 250 mL and 500 mL bottles

### 5. Anticoagulation
- Citrate (ACD-A): Typically 1:14 to 1:25 ratio
- Calcium replacement: 10 mL of 10% calcium gluconate per liter of citrate
- Heparin alternative: 1000 U bolus + 1000 U/hr

### 6. Net Fluid Balance
- Target net removal: 0–500 mL per session depending on volume status
- Adjust replacement ratio: 85-100% of removed volume

## Interpretation
- Plasma volume guides the total amount of plasma to be exchanged
- Larger exchange volumes (1.5 PV) provide greater removal efficiency but take longer
- For DIC/coagulopathy: FFP replacement is preferred to restore consumed clotting factors
- Monitor calcium closely with citrate anticoagulation
- Watch for volume overload in patients with cardiac/renal dysfunction

## References
- ASFA Guidelines for Therapeutic Apheresis, 7th Edition (2019)
- Schwartz J, et al. J Clin Apher. 2019;34:171-354
- Nadler SB, et al. Surgery 1962;51:224-232
