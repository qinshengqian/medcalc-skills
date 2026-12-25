---
name: Forrest Classification of Upper GI Bleeding
description: Classifies endoscopic findings in upper GI bleeding to estimate rebleeding risk and guide management
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query endoscopy reports from the EHR
outputs:
  - name: forrest_class
    type: string
    description: The Forrest classification (e.g., Ia, Ib, IIa, IIb, IIc, III)
  - name: description
    type: string
    description: Description of the endoscopic finding category
  - name: rebleeding_risk
    type: string
    description: Estimated rebleeding risk category (high, moderate, low)
  - name: rebleeding_rate
    type: string
    description: Approximate rebleeding rate percentage
  - name: endoscopic_treatment
    type: string
    description: Whether endoscopic hemostatic treatment is recommended
---

# Forrest Classification of Upper GI Bleeding

## Description
The Forrest Classification is an endoscopic classification system used to categorize the appearance of peptic ulcers in the setting of upper gastrointestinal bleeding. It stratifies ulcers based on the presence and type of bleeding stigmata to predict the risk of rebleeding and guide decisions regarding endoscopic therapy and monitoring.

## Clinical Use Case
This classification is used after endoscopy has been performed for upper GI bleeding. It helps clinicians:
- Estimate the likelihood of rebleeding
- Decide whether endoscopic hemostatic intervention is needed
- Determine appropriate level of monitoring and length of observation

## Classification System

| Forrest Class | Finding | Rebleeding Risk | Approx. Rate | Endoscopic Treatment |
|---------------|---------|-----------------|--------------|---------------------|
| Ia | Spurting hemorrhage (arterial) | High | ~90% | Required |
| Ib | Oozing hemorrhage | High | ~55% | Required |
| IIa | Non-bleeding visible vessel | High | ~50% | Recommended |
| IIb | Adherent clot | Moderate | ~33% | Consider (often with injection underneath) |
| IIc | Flat pigmented spot (hematin) | Low | ~7% | Not required |
| III | Clean base ulcer | Low | ~3% | Not required |

## Calculation Steps
1. Retrieve the most recent endoscopy report for the patient from the EHR
2. Parse the endoscopic findings text for key descriptors:
   - Active spurting/sputring → Forrest Ia
   - Active oozing (without spurting) → Forrest Ib
   - Non-bleeding visible vessel (without active bleeding) → Forrest IIa
   - Adherent clot (without visible vessel underneath) → Forrest IIb
   - Flat pigmented spot / hematin on ulcer base → Forrest IIc
   - Clean base without stigmata → Forrest III
3. Assign the highest-risk Forrest class identified in the findings
4. Provide rebleeding risk estimate and management recommendations

## Interpretation
- **High-risk stigmata (Forrest Ia, Ib, IIa)**: Rebleeding risk >40%. Endoscopic hemostatic therapy is indicated. Close monitoring in a monitored setting (ICU or step-down) for at least 24-72 hours after endoscopic therapy.
- **Intermediate-risk stigmata (Forrest IIb)**: Rebleeding risk ~33%. Endoscopic intervention is often considered, particularly clot removal with treatment of underlying lesion. Close observation recommended.
- **Low-risk stigmata (Forrest IIc, III)**: Rebleeding risk <10%. Endoscopic therapy generally not indicated. May be managed on a general ward with standard monitoring; early discharge may be considered for Forrest III.

## References
- Forrest JAH, Finlayson NDC, Shearman DJC. Endoscopy in gastrointestinal bleeding. Lancet. 1974;2(7877):394-397.
- Laine L, Jensen DM. Management of patients with ulcer bleeding. Am J Gastroenterol. 2012;107(3):345-360.
- Barkun AN, Bardou M, Kuipers EJ, et al. International consensus recommendations on the management of patients with nonvariceal upper gastrointestinal bleeding. Ann Intern Med. 2010;152(2):101-113.

## How to Run
bash
python "Forrest Classification of Upper GI Bleeding/scripts/main.py" --patient_id <PATIENT_ID>
