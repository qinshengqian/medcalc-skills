---
name: Webster Rating Scale for Parkinson's Disease
description: Quantifies degree of disability in Parkinson's disease across 10 clinical domains, each scored 0-3, with total scores ranging from 0 (no disability) to 30 (maximum disability).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for clinical findings.
outputs:
  - name: bradykinesia_hands
    type: integer
    description: Score (0-3) for bradykinesia of hands based on supination-pronation rate, dexterity, and micrographia.
  - name: rigidity
    type: integer
    description: Score (0-3) for rigidity based on neck/shoulder stiffness and resting rigidity.
  - name: posture
    type: integer
    description: Score (0-3) for posture based on forward flexion and arm/hand positioning.
  - name: upper_extremity_swing
    type: integer
    description: Score (0-3) for upper extremity swing during walking.
  - name: gait
    type: integer
    description: Score (0-3) for gait based on stride length, turning, and shuffling.
  - name: tremor
    type: integer
    description: Score (0-3) for tremor based on amplitude, constancy, and functional impact.
  - name: facies
    type: integer
    description: Score (0-3) for facial expression based on immobility, masked facies, and drooling.
  - name: seborrhea
    type: integer
    description: Score (0-3) for seborrhea based on perspiration and secretion characteristics.
  - name: speech
    type: integer
    description: Score (0-3) for speech based on hoarseness, volume, monotone quality, and intelligibility.
  - name: self_care
    type: integer
    description: Score (0-3) for self-care based on independence in dressing, feeding, and daily activities.
  - name: total_score
    type: integer
    description: Sum of all 10 domain scores (0-30). Higher scores indicate greater disability.
  - name: severity_classification
    type: string
    description: Classification of disease severity based on total score (mild: 1-10, moderate: 11-20, severe: 21-30).
---

# Webster Rating Scale for Parkinson's Disease

## Description
The Webster Rating Scale for Parkinson's Disease is a 10-item clinical rating scale that quantifies the degree of disability in patients with Parkinson's disease. Each item is scored from 0 (normal/absent) to 3 (severely impaired), yielding a total score range of 0-30. It assesses bradykinesia of hands, rigidity, posture, upper extremity swing, gait, tremor, facies, seborrhea, speech, and self-care.

## Clinical Use Case
Used to assess overall disease burden and disability in Parkinson's disease, monitor disease progression over time, guide treatment decisions including medication adjustments, evaluate eligibility for advanced interventions (e.g., deep brain stimulation), and inform rehabilitation and advanced care planning.

## Calculation Steps
1. Query the EHR database for the patient's most recent neurological examination findings (examination_report), admission record (admission_record for comprehensive clinical data including functional observations), and diagnostic records (diagnostic_record for functional status).
2. Combine all available clinical text sources for comprehensive scoring.
3. For each of the 10 domains, assign a score (0-3) based on the clinical descriptions:
   - **Bradykinesia of Hands**: 0=None; 1=Detectable slowing, beginning difficulty; 2=Moderate slowing with micrographia; 3=Severe, unable to write
   - **Rigidity**: 0=Non-detectable; 1=Detectable in neck/shoulders, activation phenomenon; 2=Moderate rigidity; 3=Severe, not reversed by meds
   - **Posture**: 0=Normal; 1=Beginning poker spine, head >5" forward; 2=Beginning arm flexion, head ≤6"; 3=Simian posture
   - **Upper Extremity Swing**: 0=Both arms swing well; 1=One arm decreased; 2=One arm fails to swing; 3=Both arms fail
   - **Gait**: 0=Normal stride; 1=Shortened 12-18", slow turns; 2=Moderately shortened 6-12"; 3=Shuffling <3"
   - **Tremor**: 0=None; 1=<1" peak-to-peak; 2=<4" severe but not constant; 3=>4" constant severe
   - **Facies**: 0=Normal; 1=Detectable immobility; 2=Moderate immobility; 3=Frozen facies
   - **Seborrhea**: 0=None; 1=Increased perspiration, thin secretions; 2=Obvious oiliness, thicker secretions; 3=Marked, entire face/head
   - **Speech**: 0=Clear/loud; 1=Beginning hoarseness, loss of inflection; 2=Moderate hoarseness, monotone, dysarthria; 3=Marked harshness, very difficult
   - **Self-care**: 0=No impairment; 1=Full self-care but rate impeded; 2=Requires help, very slow; 3=Continuously disabled
4. Sum all 10 domain scores to calculate the total Webster score (0-30).
5. Classify severity: Mild (1-10), Moderate (11-20), Severe (21-30).

## Interpretation
- **1-10**: Mild disability - early illness, generally independent with minor slowing
- **11-20**: Moderate disability - significant functional impairment, may require assistance with some activities
- **21-30**: Severe disability - marked functional dependence, requires significant help with daily activities

## How to Run
bash
python "Webster Rating Scale for Parkinson's Disease/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Webster DD. Critical analysis of the disability in Parkinson's disease. Modern Treatment. 1968;5:257-282.
- MDcalc: Webster Rating Scale for Parkinson's Disease. https://www.mdcalc.com/calc/3978/webster-rating-scale-parkinsons-disease
