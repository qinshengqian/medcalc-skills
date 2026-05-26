---
name: American Urological Association Symptom Index (AUA-SI)/International Prostate Symptom Score (IPSS)
description: Calculates the AUA-SI/IPSS score to assess severity of lower urinary tract symptoms (LUTS) in men with benign prostatic hyperplasia (BPH) and includes a Quality of Life (QoL) bother score.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: incomplete_emptying_score
    type: integer
    description: Score (0-5) for sensation of incomplete emptying
  - name: frequency_score
    type: integer
    description: Score (0-5) for frequency of urination (less than every 2 hours)
  - name: intermittency_score
    type: integer
    description: Score (0-5) for intermittent stream
  - name: urgency_score
    type: integer
    description: Score (0-5) for urgency to urinate
  - name: weak_stream_score
    type: integer
    description: Score (0-5) for weak stream
  - name: straining_score
    type: integer
    description: Score (0-5) for straining to urinate
  - name: nocturia_score
    type: integer
    description: Score (0-5) for nocturia (0=none, 1=1 time, 2=2 times, 3=3 times, 4=4 times, 5=5 or more)
  - name: total_ipss_score
    type: integer
    description: Total IPSS score (0-35), sum of all 7 symptom scores
  - name: severity
    type: string
    description: Symptom severity classification (Mild: 0-7, Moderate: 8-19, Severe: 20-35)
  - name: qol_score
    type: integer
    description: Quality of Life bother score (0-6)
---

# American Urological Association Symptom Index (AUA-SI)/International Prostate Symptom Score (IPSS)

## Description
The AUA-SI/IPSS is a validated 7-item questionnaire that assesses the severity of lower urinary tract symptoms (LUTS) in men, most commonly related to benign prostatic hyperplasia (BPH). It evaluates seven symptoms over the past month, each rated on a scale of 0-5. An additional Quality of Life (QoL) question assesses how much the symptoms bother the patient.

## Clinical Use Case
- Evaluating severity of BPH-related LUTS in men presenting with urinary complaints
- Guiding treatment decisions: Mild (0-7) often watchful waiting; Moderate (8-19) may warrant medication; Severe (20-35) may consider surgical intervention
- Monitoring symptom progression over time
- Used alongside clinical findings (DRE, PSA, post-void residual) to form a comprehensive assessment

## Calculation Steps
1. **Extract symptom data** from the patient's examination report (exam_findings field) in the EHR
2. **Score each of the 7 symptoms** based on frequency descriptors:
   - 0 = Not at all
   - 1 = Less than 1 time in 5
   - 2 = Less than half the time
   - 3 = About half the time
   - 4 = More than half the time
   - 5 = Almost always
   - Note: Nocturia is scored by number of episodes (0=none, 1=1 time, 2=2 times, 3=3 times, 4=4 times, 5=5+)
3. **Sum all 7 scores** to get the total IPSS score (range 0-35)
4. **Classify severity**: Mild (0-7), Moderate (8-19), Severe (20-35)
5. **Assess Quality of Life** from bother descriptions: Delighted(0), Pleased(1), Mostly satisfied(2), Mixed(3), Mostly dissatisfied(4), Unhappy(5), Terrible(6)

## Interpretation
| Total IPSS Score | Severity | Typical Management |
|-----------------|----------|-------------------|
| 0-7 | Mild | Watchful waiting; lifestyle modifications |
| 8-19 | Moderate | Consider pharmacotherapy (alpha-blockers, 5-ARIs) |
| 20-35 | Severe | Consider surgical intervention (TURP, HoLEP, etc.) |

The QoL score helps determine how much the symptoms impact the patient's life and can guide treatment urgency regardless of total score.

## References
- Barry MJ, et al. The American Urological Association symptom index for benign prostatic hyperplasia. J Urol. 1992;148(5):1549-1557.
- Cockett AT, et al. Recommendations of the International Consensus Committee concerning: 1. International Prostate Symptom Score (IPSS). Proceedings of the 3rd International Consultation on BPH. 1996.

## How to Run
bash
python AUA-SI-IPSS/scripts/main.py --patient_id <PATIENT_ID>
