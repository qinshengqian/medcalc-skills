---
name: Neck Disability Index (NDI)
description: Calculates the Neck Disability Index (NDI), a 10-item patient-reported questionnaire measuring neck-related disability across pain intensity, personal care, lifting, reading, headaches, concentration, work, driving, sleeping, and recreation.
inputs:
  - name: pain_intensity
    type: integer
    description: Pain intensity score (0-5), where 0=no pain, 5=worst imaginable pain
  - name: personal_care
    type: integer
    description: Personal care disability score (0-5), where 0=no disability, 5=fully dependent
  - name: lifting
    type: integer
    description: Lifting disability score (0-5), where 0=no difficulty, 5=cannot lift anything
  - name: reading
    type: integer
    description: Reading disability score (0-5), where 0=no difficulty, 5=cannot read at all
  - name: headaches
    type: integer
    description: Headache frequency/severity score (0-5), where 0=no headaches, 5=headaches almost all the time
  - name: concentration
    type: integer
    description: Concentration difficulty score (0-5), where 0=no difficulty, 5=cannot concentrate at all
  - name: work
    type: integer
    description: Work disability score (0-5), where 0=no limitation, 5=cannot work at all
  - name: driving
    type: integer
    description: Driving disability score (0-5), where 0=no difficulty, 5=cannot drive at all
  - name: sleeping
    type: integer
    description: Sleep disturbance score (0-5), where 0=no disturbance, 5=completely disturbed
  - name: recreation
    type: integer
    description: Recreation activity limitation score (0-5), where 0=no limitation, 5=cannot do any recreation
outputs:
  - name: ndi_total_score
    type: integer
    description: Total NDI raw score (0-50)
  - name: ndi_percentage
    type: float
    description: NDI percentage score (0-100%)
  - name: disability_category
    type: string
    description: Disability category based on percentage score
---

# Neck Disability Index (NDI)

## Description
The Neck Disability Index (NDI) is a validated, 10-item patient-reported outcome measure that quantifies disability related to neck pain. Each item is scored from 0 (no disability) to 5 (total disability), yielding a total raw score from 0 to 50, commonly expressed as a percentage (0-100%).

## Clinical Use Case
Used to assess the degree of functional limitation due to neck pain in patients with cervical spine disorders, whiplash injuries, cervical radiculopathy, cervical spondylosis, or other neck-related conditions. Useful for initial assessment, monitoring treatment response, and guiding management decisions.

## Calculation Steps
1. Obtain patient responses for each of the 10 NDI items (scored 0-5 each)
2. Sum all 10 item scores to get the raw total (range 0-50)
3. Calculate the percentage: (raw total / 50) × 100
4. Classify disability based on percentage:
   - 0-8%: No disability
   - 10-28%: Mild disability
   - 30-48%: Moderate disability
   - 50-68%: Severe disability
   - 72-100%: Complete disability

## Interpretation
- **No disability (0-8%)**: Minimal to no functional limitation from neck pain
- **Mild disability (10-28%)**: Slight limitations in daily activities
- **Moderate disability (30-48%)**: Noticeable limitations affecting multiple activities
- **Severe disability (50-68%)**: Significant limitations in most daily activities; aggressive management warranted
- **Complete disability (72-100%)**: Near-total functional impairment; urgent/comprehensive intervention needed

## References
- Vernon H, Mior S. The Neck Disability Index: a study of reliability and validity. J Manipulative Physiol Ther. 1991;14(7):409-415.
- Vernon H. The Neck Disability Index: state-of-the-art, 1991-2008. J Manipulative Physiol Ther. 2008;31(7):491-502.

## How to Run
bash
python "Neck Disability Index (NDI)/scripts/main.py" --patient_id <PATIENT_ID>

The script retrieves clinical narrative data from the EHR, maps descriptions to NDI item scores, and calculates the total NDI score and disability category.