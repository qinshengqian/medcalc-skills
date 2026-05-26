---
name: Apfel Score for Postoperative Nausea and Vomiting
description: Predicts the risk of postoperative nausea and vomiting (PONV) based on four independent patient risk factors
inputs:
  - name: gender
    type: string
    description: Patient gender (Female = 1 point, Male = 0 points)
  - name: smoking_status
    type: string
    description: Smoking status (Non-smoker = 1 point, Smoker = 0 points)
  - name: ponv_motion_sickness_history
    type: boolean
    description: History of PONV and/or motion sickness (Yes = 1 point, No = 0 points)
  - name: postoperative_opioid_use
    type: boolean
    description: Planned postoperative opioid use (Yes = 1 point, No = 0 points)
outputs:
  - name: apfel_score
    type: integer
    description: Total Apfel score (0-4), each point represents one risk factor present
  - name: ponv_risk_percentage
    type: integer
    description: Estimated probability of PONV based on the score
  - name: risk_category
    type: string
    description: Risk category (Low, Moderate, High, Very High)
---

# Apfel Score for Postoperative Nausea and Vomiting

## Description
The Apfel Score is a validated, simplified risk stratification tool for predicting the probability of postoperative nausea and vomiting (PONV). It uses four independent patient-related risk factors, each contributing one point to the total score.

## Clinical Use Case
This score is used preoperatively to assess a patient's risk of PONV, guiding decisions about antiemetic prophylaxis (single-agent, dual-agent, or multimodal) and anesthetic technique modifications (e.g., TIVA with propofol vs. volatile anesthetics).

## Calculation Steps
1. **Female Gender**: Assign 1 point if the patient is female, 0 if male.
2. **Non-smoker**: Assign 1 point if the patient is a non-smoker, 0 if a smoker.
3. **History of PONV or Motion Sickness**: Assign 1 point if the patient has a history of PONV and/or motion sickness, 0 if not.
4. **Postoperative Opioid Use**: Assign 1 point if postoperative opioids are planned, 0 if not.
5. **Sum**: Add all points for a total score of 0-4.

## Interpretation
| Score | PONV Risk | Risk Category | Prophylaxis Recommendation |
|-------|-----------|---------------|---------------------------|
| 0     | ~10%      | Low           | No prophylaxis or single-agent |
| 1     | ~20%      | Low-Moderate  | Consider single-agent prophylaxis |
| 2     | ~40%      | Moderate      | Dual-agent prophylaxis recommended |
| 3     | ~60%      | High          | Multimodal prophylaxis + consider TIVA |
| 4     | ~80%      | Very High     | Multimodal prophylaxis + TIVA mandatory |

### Prophylaxis Strategy by Risk Level
- **Score 0-1 (Low Risk, ~10-20%)**: Routine care; no prophylaxis or single agent if desired.
- **Score 2 (Moderate Risk, ~40%)**: Single-agent or dual-agent prophylaxis (e.g., ondansetron 4 mg IV + dexamethasone 4-8 mg IV).
- **Score 3 (High Risk, ~60%)**: Multimodal prophylaxis (ondansetron + dexamethasone + scopolamine patch) + consider TIVA with propofol instead of volatile anesthetics.
- **Score 4 (Very High Risk, ~80%)**: Full multimodal prophylaxis + TIVA with propofol + minimize opioid use + consider additional rescue antiemetics.

## References
- Apfel CC, et al. A simplified risk score for predicting postoperative nausea and vomiting. Anesthesiology. 1999;91(3):693-700.
- Apfel CC, et al. Evidence-based analysis of risk factors for postoperative nausea and vomiting. Br J Anaesth. 2012;109(5):742-753.
- Gan TJ, et al. Fourth Consensus Guidelines for the Management of Postoperative Nausea and Vomiting. Anesth Analg. 2020;131(2):411-448.

## How to Run
bash
python "Apfel Score for Postoperative Nausea and Vomiting/scripts/main.py" --patient_id <PATIENT_ID>
