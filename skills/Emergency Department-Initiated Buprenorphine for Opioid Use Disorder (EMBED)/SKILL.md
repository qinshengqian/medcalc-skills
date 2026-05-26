---
name: Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)
description: Assess OUD, opioid withdrawal severity, and treatment readiness for ED-initiated buprenorphine therapy.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: oud_present
    type: boolean
    description: Whether the patient has a documented diagnosis of opioid use disorder
  - name: cows_score
    type: integer
    description: Clinical Opiate Withdrawal Scale score assessing withdrawal severity
  - name: withdrawal_severity
    type: string
    description: Qualitative withdrawal severity category (None/Mild, Mild/Moderate, Moderate/Severe)
  - name: patient_ready
    type: boolean
    description: Whether the patient is ready to start treatment with buprenorphine
  - name: contraindications
    type: string
    description: Any identified contraindications to buprenorphine initiation
  - name: recommendation
    type: string
    description: EMBED pathway recommendation (Initiate buprenorphine, Refer for treatment, or Does not meet criteria)
---

# Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)

## Description
The EMBED (EMergency Department-Initiated BuprenorphinE for opioid use Disorder) calculator is a clinical decision support tool developed by the Yale Addiction Implementation Science Team. It systematically assesses whether a patient presenting to the emergency department (or ICU) with opioid use disorder (OUD) meets criteria for initiating buprenorphine therapy. The tool evaluates three core domains: (1) presence of opioid use disorder, (2) severity of opioid withdrawal as measured by the COWS score, and (3) patient readiness for treatment. It also screens for contraindications such as true buprenorphine allergy, severe liver disease, or pregnancy (which requires a modified approach).

## Clinical Use Case
This calculator is used when a patient presents with signs of opioid withdrawal and has a known or suspected opioid use disorder. It is particularly relevant in emergency department and ICU settings where rapid assessment and treatment initiation can improve outcomes and linkage to outpatient treatment. The EMBED trial demonstrated that ED-initiated buprenorphine significantly increases engagement in addiction treatment at 30 days compared to referral alone.

## Calculation Steps
1. **Confirm Opioid Use Disorder**: Verify the patient has a documented or clinically assessed diagnosis of OUD (per DSM-5 criteria) from the diagnostic record or clinical assessment.
2. **Assess Withdrawal Severity**: Calculate or retrieve the COWS (Clinical Opiate Withdrawal Scale) score:
   - COWS < 8: None to mild withdrawal
   - COWS 8–12: Mild to moderate withdrawal
   - COWS > 12: Moderate to severe withdrawal
3. **Evaluate Contraindications**: Screen for:
   - True allergy to buprenorphine
   - Severe hepatic impairment (Child-Pugh Class C)
   - Pregnancy (requires specialized approach, not a strict contraindication)
   - Inability to manage sublingual secretions (e.g., intubated patients may need to be more alert)
4. **Assess Treatment Readiness**: Determine if the patient is willing to start buprenorphine treatment today via Brief Negotiation Interview or clinical judgment.
5. **Apply EMBED Decision Logic**:
   - If OUD present + COWS > 12 (moderate-severe withdrawal) + ready for treatment + no contraindications → **Initiate buprenorphine**
   - If OUD present + COWS 8–12 (mild-moderate withdrawal) + ready → May initiate with close monitoring
   - If OUD present but not ready → Provide Brief Negotiation Interview, offer referral
   - If OUD not confirmed → Does not meet criteria; reassess or refer

## Interpretation
- **Initiate Buprenorphine**: Patient meets all criteria. Start with buprenorphine-naloxone 4 mg/1 mg sublingual; may repeat in 1–2 hours if withdrawal persists. Target total initial dose 8–16 mg/day based on tolerance and withdrawal severity.
- **Refer for Treatment**: Patient has OUD but may not be ready for immediate initiation. Provide warm handoff to outpatient treatment program.
- **Does Not Meet Criteria**: OUD not confirmed or contraindication present. Do not initiate buprenorphine; consider alternative analgesia and addiction medicine consultation.

## How to Run
Execute the skill script with the patient ID:
bash
python "Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)/scripts/main.py" --patient_id <PATIENT_ID>

Optional overrides:
- `--cows_score <int>`: Override the EHR-derived COWS score with a previously calculated value
- `--ready <true|false>`: Override the treatment readiness assessment

Example:
bash
python "Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)/scripts/main.py" --patient_id P000418_8c4ed757 --cows_score 19


## References
1. D'Onofrio G, et al. Emergency Department–Initiated Buprenorphine for Opioid Use Disorder. JAMA Netw Open. 2023;6(6):e2317585.
2. Melnick ER, et al. EMBED: A Pragmatic Trial of User-Centered Clinical Decision Support to Implement ED-Initiated Buprenorphine. Ann Emerg Med. 2021.
3. Yale Addiction Implementation Science Team. MDCalc EMBED Calculator. https://www.mdcalc.com/calc/10484/