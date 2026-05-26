---
name: tPA Contraindications for Ischemic Stroke
description: >
  Systematic evaluation of absolute and relative contraindications to intravenous
  alteplase (tPA) for acute ischemic stroke based on AHA/ASA guidelines.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: absolute_contraindications
    type: string
    description: List of absolute contraindications identified
  - name: relative_contraindications
    type: string
    description: List of relative contraindications identified
  - name: tpa_eligible
    type: string
    description: Whether the patient appears eligible for IV tPA
  - name: summary
    type: string
    description: Overall assessment summary
---

# tPA Contraindications for Ischemic Stroke

## Description
This calculator systematically evaluates absolute and relative contraindications to intravenous alteplase (tPA) administration for acute ischemic stroke, based on the American Heart Association/American Stroke Association (AHA/ASA) guidelines. It checks patient data from the EHR including vital signs, laboratory results, medication history, imaging findings, and medical history to determine eligibility.

## Clinical Use Case
Used when a patient presents with acute ischemic stroke within the thrombolysis time window (0-4.5 hours from last known well) and the clinician needs to systematically verify there are no contraindications before administering IV tPA.

## Absolute Contraindications (AHA/ASA Guidelines)
1. Active internal bleeding or acute trauma (fracture) on examination
2. Intracranial hemorrhage on CT/MRI
3. Subarachnoid hemorrhage suspicion
4. Recent (within 3 months) intracranial/spinal surgery, serious head trauma, or prior stroke
5. History of intracranial hemorrhage
6. Unruptured and unsecured intracranial aneurysm
7. Arterial puncture at noncompressible site within 7 days
8. Bacterial endocarditis, intracardiac thrombus
9. Recent GI or urinary tract hemorrhage (within 21 days)
10. Platelet count <100,000/mm³
11. INR >1.7 or PT >15 seconds
12. Current use of direct thrombin inhibitors or direct factor Xa inhibitors with elevated sensitive lab tests
13. Current use of warfarin with INR >1.7
14. Dose of unfractionated heparin within 48 hours with elevated aPTT
15. Blood glucose <50 mg/dL
16. CT shows extensive multilobar infarction (hypodensity >1/3 MCA territory)
17. Seizure at onset with postictal residual neurological impairments (if stroke mimicker suspected)

## Relative Contraindications (AHA/ASA Guidelines - may be considered on case-by-case basis)
1. Blood pressure >185/110 mmHg (must be lowered before tPA)
2. Blood glucose >400 mg/dL (requires correction)
3. NIHSS >25 (severe stroke - benefit/risk must be weighed carefully)
4. Rapidly improving symptoms (minor stroke)
5. Seizure at onset (if stroke confirmed by imaging)
6. Pregnancy
7. Major surgery or serious trauma within 14 days
8. GI or urinary tract hemorrhage within 21 days
9. Arterial puncture at noncompressible site within 7 days
10. Recent myocardial infarction (within 3 months)

## Calculation Steps
1. Query patient demographics, vital signs, lab results, medications, imaging, and medical history from EHR
2. Check each absolute contraindication against available data
3. Check each relative contraindication against available data
4. Determine overall tPA eligibility status
5. Provide summary assessment with specific findings

## Interpretation
- **No contraindications identified**: Patient is eligible for IV tPA
- **Only relative contraindications**: tPA may be considered after weighing risks/benefits and addressing modifiable factors (e.g., lowering BP)
- **Any absolute contraindication identified**: tPA should NOT be administered

## References
- AHA/ASA Guidelines for Early Management of Patients With Acute Ischemic Stroke (2019)
- AHA/ASA Scientific Rationale for Inclusion and Exclusion Criteria for IV Alteplase in Acute Ischemic Stroke (2016)

## How to Run
bash
python "tPA Contraindications for Ischemic Stroke/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR for vital signs, lab results, medications, imaging, medical history, and demographics
2. Systematically evaluate each absolute and relative contraindication with negation-aware text analysis
3. Determine overall tPA eligibility
4. Print a comprehensive assessment summary
