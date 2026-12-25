---
name: Revised Opioid Risk Tool (ORT-OUD)
description: Measures risk of developing opioid use disorder in patients with chronic pain receiving opioid therapy. This revision removes the preadolescent sexual abuse item and all sex-based weighting.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: ort_oud_score
    type: integer
    description: Total Revised ORT-OUD score (0-9)
  - name: risk_category
    type: string
    description: Risk stratification - Low/Moderate (<3) or High (>=3)
  - name: positive_factors
    type: string
    description: List of risk factors present for the patient
---

# Revised Opioid Risk Tool (ORT-OUD)

## Description
The Revised Opioid Risk Tool (ORT-OUD) is a brief screening tool designed to predict the risk of developing opioid use disorder (OUD) in patients with chronic non-cancer pain who are being considered for or are receiving opioid therapy. This revised version removes the preadolescent sexual abuse item and eliminates all sex-based weighting, based on new evidence from the original ORT validation study.

## Clinical Use Case
Use this tool when:
- A patient with chronic pain is being considered for opioid therapy
- Risk stratification is needed before initiating or continuing opioid prescriptions
- Determining the intensity of monitoring and safeguard strategies for patients on chronic opioids
- Evaluating patients with known OUD who require ongoing pain management

## Calculation Steps
The ORT-OUD consists of 9 binary (yes/no) items, each scored +1 if present:

1. **Age 16-45**: +1 if patient's age is between 16 and 45 years
2. **History of depression**: +1 if documented history of depressive disorder
3. **History of ADD, OCD, bipolar disorder, or schizophrenia**: +1 if any of these psychiatric conditions documented
4. **Personal history of alcohol abuse**: +1 if documented personal alcohol use disorder or abuse
5. **Personal history of illegal drug abuse**: +1 if documented personal illicit substance use disorder
6. **Personal history of prescription drug abuse**: +1 if documented personal prescription medication misuse (includes OUD from prescription opioids)
7. **Family history of alcohol abuse**: +1 if first-degree relative with alcohol use disorder
8. **Family history of illegal drug abuse**: +1 if first-degree relative with illicit substance use disorder
9. **Family history of prescription drug abuse**: +1 if first-degree relative with prescription medication misuse

**Total Score**: Sum of all positive items (range 0-9)

## Interpretation
- **Score 0-2**: Low/Moderate risk - Standard precautions apply
- **Score >=3**: High risk - Enhanced precautions required

### Management Recommendations
**For all patients:**
- Educate on safe use, storage, disposal, and therapy risks
- Check the PDMP (Prescription Drug Monitoring Program)
- Obtain informed consent and complete a written opioid treatment agreement
- Schedule routine follow-up and periodic drug screens

**For high-risk patients (score >=3):**
- Consider non-opioid or multimodal analgesia, when feasible
- If opioids are unavoidable, start at the lowest effective dose and shortest course possible
- Add safeguards including:
  - Naloxone co-prescription
  - Mandatory in-person refills
  - Pill counts
  - More frequent follow-up
- Consider referral to pain management or addiction medicine

## References
- Cheatle MD, Compton PA, Dhingra L, Wasser TE, O'Brien CP. Development of the Revised Opioid Risk Tool to Predict Opioid Use Disorder in Patients with Chronic Noncancer Pain. J Pain. 2019;20(5):542-552.
- NIDA. Opioid Risk Tool - OUD (ORT-OUD). https://nida.nih.gov/nidamed-medical-health-professionals/screening-tools-resources/opioid-risk-tool-oud-ort-oud

## How to Run
bash
python "Revised Opioid Risk Tool (ORT-OUD)/scripts/main.py" --patient_id <PATIENT_ID>

