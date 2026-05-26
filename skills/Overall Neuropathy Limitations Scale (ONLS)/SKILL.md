---
name: Overall Neuropathy Limitations Scale (ONLS)
description: Quantifies severity of peripheral neuropathy by assessing functional limitations in upper and lower limbs. Arm scale (0-5) + Leg scale (0-7) = Total (0-12).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: arm_grade
    type: integer
    description: Arm disability grade from 0 (normal) to 5 (no purposeful movement)
  - name: leg_grade
    type: integer
    description: Leg disability grade from 0 (no limitation) to 7 (no purposeful leg movement)
  - name: total_onls
    type: integer
    description: Total ONLS score from 0 (no disability) to 12 (maximum disability)
---

# Overall Neuropathy Limitations Scale (ONLS)

## Description
The Overall Neuropathy Limitations Scale (ONLS) is a validated clinical instrument that quantifies the severity of functional limitations in patients with peripheral neuropathy. It was derived by modifying the Overall Disability Sum Score (ODSS) to include assessment of difficulty with running and climbing stairs, thereby reducing the ceiling effect. The ONLS assesses both upper and lower limb functions through a structured interview and observation.

## Clinical Use Case
The ONLS is used to:
- Objectively quantify functional limitations in peripheral neuropathy patients
- Stratify severity of impairment
- Guide rehabilitation intensity
- Establish a baseline to track response to therapy
- Serve as an outcome measure in clinical trials

It is validated for use in Guillain-Barré syndrome (GBS), chronic inflammatory demyelinating polyradiculoneuropathy (CIDP), paraprotein-associated demyelinating neuropathy, Charcot-Marie-Tooth disease, and other peripheral neuropathies.

## Calculation Steps

### Arms Scale (0-5)
1. Determine if the patient has any symptoms in their hands or arms (e.g., tingling, numbness, or weakness)
2. Assess the following functions:
   - Wash and brush their hair
   - Turn a key in a lock
   - Use a knife and fork together (or spoon if knife and fork not used)
   - Do or undo buttons or zips
   - Dress the upper part of their body excluding buttons or zips
3. Score each function as: Not affected / Affected but not prevented / Prevented
4. Assign arm grade:
   - **0** = Normal
   - **1** = Minor symptoms in one or both arms but not affecting any of the functions listed
   - **2** = Disability in one or both arms affecting but not preventing any of the functions listed
   - **3** = Disability in one or both arms preventing at least one but not all functions listed
   - **4** = Disability in both arms preventing all functions listed but purposeful movement still possible
   - **5** = Disability in both arms preventing all purposeful movements

### Legs Scale (0-7)
1. Determine if the patient has difficulty running or climbing stairs
2. Determine if the patient has difficulty with walking
3. Determine if their gait looks abnormal
4. Determine how they mobilize for about 10 metres (33 feet)
5. Determine if the patient uses ankle foot orthoses/braces
6. Assign leg grade:
   - **0** = Walking/climbing stairs/running not affected
   - **1** = Walking/climbing stairs/running is affected, but gait does not look abnormal
   - **2** = Walks independently but gait looks abnormal
   - **3** = Requires unilateral support to walk 10 metres (stick, single crutch, one arm)
   - **4** = Requires bilateral support to walk 10 metres (sticks, crutches, crutch and arm, frame)
   - **5** = Requires wheelchair to travel 10 metres but able to stand and walk 1 metre with the help of one person
   - **6** = Restricted to wheelchair, unable to stand and walk 1 metre with the help of one person, but able to make some purposeful leg movements
   - **7** = Restricted to wheelchair or bed most of the day, unable to make any purposeful movements of the legs

### Total ONLS Score
Total ONLS = Arm grade (0-5) + Leg grade (0-7) = Range 0-12

## Interpretation
- **0**: No disability
- **1-3**: Mild disability
- **4-6**: Moderate disability
- **7-9**: Severe disability
- **10-12**: Very severe/maximum disability

Note: A 1-point change in either subscale represents a clinically meaningful change in disability, except for changes between 0 and 1 on the arm scale which may not be clinically significant in all patients.

## How to Run
bash
python "Overall Neuropathy Limitations Scale (ONLS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Graham RC, Hughes RAC. A modified peripheral neuropathy scale: the Overall Neuropathy Limitations Scale. J Neurol Neurosurg Psychiatry. 2006;77(8):973-976.
2. Merkies IS, Schmitz PI, van der Meché FG, et al. Clinimetric evaluation of a new overall disability scale in immune mediated polyneuropathies. J Neurol Neurosurg Psychiatry. 2002;72(5):596-601.