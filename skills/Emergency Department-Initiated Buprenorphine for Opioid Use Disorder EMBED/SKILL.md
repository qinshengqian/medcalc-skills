---
name: Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)
description: Assesses OUD, opioid withdrawal severity, and treatment readiness for ED/ICU-initiated buprenorphine therapy using the EMBED clinical decision support framework.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query the EHR database for diagnoses, COWS score, and clinical context
  - name: oud_present
    type: boolean
    description: Whether the patient meets diagnostic criteria for Opioid Use Disorder
  - name: cows_score
    type: integer
    description: Clinical Opiate Withdrawal Scale score (0-48); >12 indicates moderate to severe withdrawal
  - name: patient_ready
    type: boolean
    description: Whether the patient is ready and willing to start buprenorphine treatment today
  - name: provider_waiver
    type: boolean
    description: Whether the prescribing provider has a DEA waiver (X-number) to prescribe buprenorphine
  - name: is_pregnant
    type: boolean
    description: Whether the patient is currently pregnant (affects buprenorphine formulation choice)
  - name: has_true_allergy
    type: boolean
    description: Whether the patient has a true allergy to buprenorphine or naloxone
  - name: has_severe_liver_disease
    type: boolean
    description: Whether the patient has severe hepatic impairment (Child-Pugh Class C), a contraindication
outputs:
  - name: recommendation
    type: string
    description: Clinical recommendation - 'Initiate buprenorphine' or 'Does not meet criteria'
  - name: withdrawal_category
    type: string
    description: Categorized withdrawal severity (None to Mild, Mild to Moderate, Moderate to Severe)
  - name: contraindications
    type: string
    description: Any identified contraindications to buprenorphine initiation
  - name: next_steps
    type: string
    description: Recommended clinical next steps based on EMBED pathway
---

# Emergency Department-Initiated Buprenorphine for Opioid Use Disorder (EMBED)

## Description
The EMBED (EMergency Department-Initiated BuprenorphinE for Opioid Use Disorder) clinical decision support tool guides clinicians through a structured assessment to determine whether a patient with opioid use disorder (OUD) is appropriate for ED or ICU-initiated buprenorphine therapy. It integrates OUD diagnosis confirmation, withdrawal severity measurement (via COWS score), patient readiness assessment, and contraindication screening into a single actionable recommendation.

## Clinical Use Case
This calculator is used when a patient presents to the emergency department or ICU with findings suggestive of opioid use disorder and is in active withdrawal. It helps clinicians systematically evaluate whether buprenorphine initiation is appropriate at the point of care, rather than deferring to outpatient referral alone. Early initiation has been shown to improve treatment retention at 30 days and reduce illicit opioid use.

## Calculation Steps
1. **Confirm OUD**: Verify the patient meets DSM-5 criteria for opioid use disorder (documented in problem list, diagnostic records, or clinical assessment).
2. **Assess Withdrawal Severity**: Calculate COWS score and categorize:
   - <8: None to Mild
   - 8-12: Mild to Moderate
   - >12: Moderate to Severe
3. **Evaluate Readiness**: Determine if the patient is willing to start treatment with buprenorphine today (Brief Negotiation Interview may be used).
4. **Screen Contraindications**: Check for true buprenorphine/naloxone allergy, severe liver disease (Child-Pugh C), and pregnancy status.
5. **Confirm Provider Waiver**: Verify prescribing provider has DEA waiver (X-number) for buprenorphine.
6. **Determine Recommendation**: If OUD present, COWS >12, patient ready, no contraindications, and provider has waiver → Initiate buprenorphine. Otherwise, provide referral and harm reduction counseling.

## Interpretation
- **Initiate buprenorphine**: Patient meets all criteria for ED-initiated therapy. Start with 4 mg sublingual buprenorphine-naloxone; may repeat 4 mg in 1-2 hours if withdrawal persists (max 8-16 mg Day 1). Coordinate follow-up within 24-72 hours.
- **Does not meet criteria**: Patient does not meet one or more criteria. Provide referral to opioid treatment program, offer harm reduction resources (naloxone kit, syringe services), and consider alternative analgesia strategies.

## Special Considerations
- **Intubated patients**: Ensure patient is alert enough to manage secretions before sublingual administration.
- **CKD**: Buprenorphine is safe in renal impairment; no dose adjustment needed.
- **Precipitated withdrawal risk**: Ensure adequate withdrawal (COWS ≥8-12) before first dose to minimize risk of buprenorphine-precipitated withdrawal.
- **Pregnancy**: Use buprenorphine monoproduct (without naloxone) in pregnant patients.

## References
- D'Onofrio G, et al. Emergency Department-Initiated Buprenorphine for Opioid Use Disorder. JAMA Netw Open. 2023.
- Melnick ER, et al. EMBED: A Pragmatic Trial of User-Centered Clinical Decision Support. Ann Emerg Med. 2021.
- MDCalc EMBED Calculator: https://www.mdcalc.com/calc/10484/emergency-department-initiated-buprenorphine-opioid-use-disorder-embed

## How to Run
bash
python "Emergency Department-Initiated Buprenorphine for Opioid Use Disorder EMBED/scripts/main.py" --patient_id <PATIENT_ID>
