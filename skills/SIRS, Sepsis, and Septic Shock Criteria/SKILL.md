---
name: SIRS, Sepsis, and Septic Shock Criteria
description: Classifies adult patients into SIRS, Sepsis, Severe Sepsis, or Septic Shock based on the 1992/2001 ACCP/SCCM Consensus Conference (Sepsis-1/Sepsis-2) criteria, with additional Sepsis-3 (2016) classification.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: sirs_present
    type: boolean
    description: Whether the patient meets SIRS criteria (≥2 of 4 criteria)
  - name: sirs_criteria_met
    type: string
    description: List of which SIRS criteria are met (temperature, heart_rate, respiratory_rate, leukocyte_bands)
  - name: sepsis_present
    type: boolean
    description: Whether the patient meets sepsis criteria (SIRS + suspected/proven infection)
  - name: severe_sepsis
    type: boolean
    description: Whether the patient meets severe sepsis criteria (sepsis + organ dysfunction)
  - name: septic_shock
    type: boolean
    description: Whether the patient meets septic shock criteria (sepsis + persistent hypotension/tissue hypoperfusion despite fluid resuscitation)
---

# SIRS, Sepsis, and Septic Shock Criteria

## Description
This calculator systematically classifies adult patients into SIRS, Sepsis, Severe Sepsis, or Septic Shock based on the 1992/2001 ACCP/SCCM Consensus Conference definitions (Sepsis-1/Sepsis-2), and also provides Sepsis-3 (2016) classification. It integrates vital signs, laboratory results, medication orders, and diagnostic records from the EHR to provide a comprehensive sepsis assessment.

## Clinical Use Case
- Used to risk-stratify adult patients with suspected infection
- Guides escalation of care, empiric antibiotic initiation, and level of monitoring
- Helps distinguish between systemic inflammatory response, sepsis, severe sepsis, and septic shock
- Critical for determining resuscitation intensity and monitoring requirements

## Calculation Steps

### Step 1: SIRS Criteria Assessment
Requires ≥2 of 4 criteria:

1. **Temperature**: >38°C (100.4°F) or <36°C (96.8°F)
2. **Heart Rate**: >90 beats/min
3. **Respiratory Rate**: >20 breaths/min OR PaCO2 <32 mmHg (<4.3 kPa)
4. **Leukocyte Count**: WBC >12,000/mm³, <4,000/mm³, OR >10% immature (band) forms

### Step 2: Sepsis
SIRS (≥2 criteria) + suspected or proven infection (based on diagnostic records, clinical assessment, culture data)

### Step 3: Severe Sepsis
Sepsis + one or more organ dysfunctions:
- **Cardiovascular**: SBP <90 mmHg, MAP <65 mmHg, or need for vasopressors to maintain MAP ≥65
- **Tissue hypoperfusion**: Lactate >4 mmol/L (or >2 mmol/L as hyperlactatemia)
- **Renal**: Creatinine >2.0 mg/dL or acute kidney injury
- **Hematologic**: Platelet count <100,000/μL
- **Respiratory**: PaO2/FiO2 <200 (ARDS) or acute respiratory failure
- **Hepatic**: Bilirubin >2.0 mg/dL
- **Neurological**: Acute altered mental status (GCS <15 or decline)

### Step 4: Septic Shock
Sepsis + persisting hypotension (MAP <65 mmHg) or tissue hypoperfusion (lactate >4 mmol/L) despite adequate fluid resuscitation (30 mL/kg crystalloid)
- Also defined per Sepsis-3: Sepsis + need for vasopressors to maintain MAP ≥65 mmHg AND lactate >2 mmol/L despite adequate volume resuscitation

### Step 5: Sepsis-3 Classification (2016)
- Sepsis = SOFA score increase ≥2 points from baseline due to infection
- Septic Shock = Sepsis + vasopressor requirement for MAP ≥65 mmHg AND lactate >2 mmol/L despite fluid resuscitation

## Interpretation
- **SIRS only**: Systemic inflammation present; monitor for progression; consider infection workup
- **Sepsis**: Infection with systemic response; initiate empiric antibiotics and close monitoring
- **Severe Sepsis**: Organ dysfunction present; aggressive resuscitation, ICU-level care, broad-spectrum antibiotics
- **Septic Shock**: Life-threatening; immediate hemodynamic support, vasopressors, ICU care; mortality risk 40-50%+

## References
- Bone RC, et al. Definitions for sepsis and organ failure and guidelines for the use of innovative therapies in sepsis. Chest. 1992;101(6):1644-1655.
- Levy MM, et al. 2001 SCCM/ESICM/ACCP/ATS/SIS International Sepsis Definitions Conference. Crit Care Med. 2003;31(4):1250-1256.
- Singer M, et al. The Third International Consensus Definitions for Sepsis and Septic Shock (Sepsis-3). JAMA. 2016;315(8):801-810.
- Surviving Sepsis Campaign: International Guidelines for Management of Sepsis and Septic Shock (2021)

## How to Run
bash
python "SIRS, Sepsis, and Septic Shock Criteria/scripts/main.py" --patient_id <PATIENT_ID>
