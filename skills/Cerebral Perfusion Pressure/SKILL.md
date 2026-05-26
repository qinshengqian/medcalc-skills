---
name: Cerebral Perfusion Pressure
description: Calculates CPP (MAP - ICP) to assess adequacy of cerebral blood flow in patients with elevated intracranial pressure.
inputs:
  - name: systolic_pressure
    type: float
    description: Systolic blood pressure in mmHg (optional if MAP available)
  - name: diastolic_pressure
    type: float
    description: Diastolic blood pressure in mmHg (optional if MAP available)
  - name: map
    type: float
    description: Direct mean arterial pressure in mmHg from arterial line (used if BP not available; overrides calculation)
  - name: icp
    type: float
    description: Intracranial pressure in mmHg (from ICP monitor)
  - name: age_years
    type: float
    description: Patient age in years (enables age-specific CPP targets per BTF pediatric guidelines)
outputs:
  - name: map
    type: float
    description: Mean arterial pressure in mmHg
  - name: cpp
    type: float
    description: Cerebral perfusion pressure in mmHg
  - name: interpretation
    type: string
    description: Clinical interpretation of CPP value
---

# Cerebral Perfusion Pressure

## Description
Cerebral Perfusion Pressure (CPP) is the net pressure gradient driving cerebral blood flow. It is calculated as the difference between Mean Arterial Pressure (MAP) and Intracranial Pressure (ICP). CPP is a critical parameter in managing patients with traumatic brain injury, intracranial hemorrhage, brain tumors, and other conditions causing elevated ICP.

## Clinical Use Case
- Neurocritical care monitoring of patients with elevated ICP
- Guiding hemodynamic management (pressor support, ICP-lowering interventions)
- Assessing adequacy of cerebral blood flow in brain injury, hemorrhage, or mass effect
- Determining when to escalate ICP management or adjust CPP targets

## Calculation Steps
1. **Calculate MAP**: MAP = Diastolic BP + (Systolic BP - Diastolic BP) / 3
2. **Calculate CPP**: CPP = MAP - ICP
3. **Interpret result** (age-specific thresholds per BTF guidelines):

   **Adults (≥18 years):**
   - CPP ≥ 70 mmHg: Adequate cerebral perfusion
   - CPP 60-69 mmHg: Borderline perfusion; close monitoring needed
   - CPP 50-59 mmHg: Inadequate perfusion; intervention likely needed
   - CPP < 50 mmHg: Critically low; high risk of cerebral ischemia and poor outcome

   **Children 6-17 years:**
   - CPP ≥ 55 mmHg: Adequate cerebral perfusion
   - CPP 50-54 mmHg: Borderline/inadequate; intervention recommended to reach ≥50 mmHg
   - CPP 40-49 mmHg: Critically low; HIGH RISK of cerebral ischemia; aggressive intervention needed
   - CPP < 40 mmHg: Devastatingly low; EXTREME RISK of irreversible ischemia

   **Infants/Young Children 0-5 years:**
   - CPP ≥ 45 mmHg: Adequate cerebral perfusion
   - CPP 40-44 mmHg: Borderline/inadequate; intervention recommended to reach ≥40 mmHg
   - CPP 30-39 mmHg: Critically low; HIGH RISK of cerebral ischemia; aggressive intervention needed
   - CPP < 30 mmHg: Devastatingly low; EXTREME RISK of irreversible ischemia

## Interpretation
- Normal CPP targets are age-specific (see Calculation Steps above)
- Brain Trauma Foundation guidelines recommend:
  - Adults: CPP ≥ 60 mmHg
  - Children 6-17 years: CPP ≥ 50 mmHg
  - Children 0-5 years: CPP ≥ 40 mmHg
- Sustained CPP below age-specific targets is associated with cerebral ischemia and poor outcomes
- In patients with brain metastases and elevated ICP, maintaining adequate CPP is essential to prevent secondary brain injury
- CPP must be interpreted in clinical context alongside GCS, pupil exam, and neuroimaging

## How to Run
bash
python "Cerebral Perfusion Pressure/scripts/main.py" --patient_id <PATIENT_ID> [--icp <ICP_VALUE>] [--map <MAP_VALUE>] [--age <AGE_IN_YEARS>]

Optional arguments:
  --icp   : Intracranial pressure in mmHg (if not provided, searched in DB)
  --map   : Mean arterial pressure in mmHg (if not provided, calculated from DB blood pressure)
  --age   : Patient age in years (enables age-specific CPP targets per BTF pediatric guidelines)


## References
- Brain Trauma Foundation. Guidelines for the Management of Severe Traumatic Brain Injury. 4th Edition. 2016.
- Kochanek PM et al. Guidelines for the Management of Pediatric Severe Traumatic Brain Injury. 3rd Edition. Pediatr Crit Care Med. 2019;20(3S Suppl 1):S1-S82.
- Rosner MJ et al. Cerebral perfusion pressure: management protocol and clinical results. J Neurosurg. 1995;83(6):949-962.
- Czosnyka M, Pickard JD. Monitoring and interpretation of intracranial pressure. J Neurol Neurosurg Psychiatry. 2004;75(6):813-821.