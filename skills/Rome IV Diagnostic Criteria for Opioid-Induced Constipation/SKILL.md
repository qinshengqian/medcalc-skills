---
name: Rome IV Diagnostic Criteria for Opioid-Induced Constipation
description: Official Rome IV criteria for diagnosing opioid-induced constipation (OIC) based on temporal relationship with opioid therapy and specific bowel symptom criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: criterion1_temporal_relationship
    type: boolean
    description: Whether new or worsening constipation symptoms began with opioid initiation, change, or increase
  - name: symptom_criteria_met_count
    type: integer
    description: Number of the 6 symptom criteria met (must be >=2 for diagnosis)
  - name: symptom_criteria_details
    type: string
    description: Details on which symptom criteria are met, missing, or not met
  - name: criterion3_rare_loose_stools
    type: boolean
    description: Whether loose stools are rarely present without laxatives
  - name: rome_iv_diagnosis
    type: string
    description: Final Rome IV diagnostic result (Positive/Negative/Insufficient Data)
  - name: red_flag_features
    type: string
    description: Any red flag features that warrant further evaluation even if OIC is present
---

# Rome IV Diagnostic Criteria for Opioid-Induced Constipation

## Description
The Rome IV Diagnostic Criteria for Opioid-Induced Constipation (OIC) provides a standardized framework for diagnosing constipation that is specifically caused or worsened by opioid therapy. Unlike functional constipation, OIC has a direct temporal relationship with opioid use and may be less responsive to conventional laxative therapy.

## Clinical Use Case
Use this calculator in patients who present with constipation symptoms in the setting of current or recent opioid use. It helps differentiate OIC from other causes of constipation and guides appropriate treatment decisions, including consideration of peripherally acting μ-opioid receptor antagonists (PAMORAs).

## Calculation Steps

### Step 1: Confirm Temporal Relationship (Criterion 1)
Verify that the patient has new or worsening symptoms of constipation that began when initiating, changing, or increasing opioid therapy.

### Step 2: Assess Symptom Criteria (Criterion 2)
Determine if ≥2 of the following are present:
1. Straining during more than ¼ (25%) of defecations
2. Lumpy or hard stools (Bristol Stool Form Scale 1–2) more than ¼ (25%) of defecations
3. Sensation of incomplete evacuation more than ¼ (25%) of defecations
4. Sensation of anorectal obstruction/blockage more than ¼ (25%) of defecations
5. Manual maneuvers to facilitate more than ¼ (25%) of defecations (e.g., digital evacuation, pelvic floor support)
6. Fewer than 3 spontaneous bowel movements per week

### Step 3: Confirm Rare Loose Stools (Criterion 3)
Loose stools are rarely present without the use of laxatives.

### Step 4: Check for Red Flag Features
Evaluate for features requiring further workup even if OIC is present:
- Signs or symptoms of GI bleeding
- Unexplained iron deficiency anemia
- Unintentional weight loss
- Palpable abdominal mass or lymphadenopathy
- Family history of colon cancer without age-appropriate screening
- Onset of symptoms age ≥50 without age-appropriate colon cancer screening
- Sudden or acute onset of new change in bowel habit prior to opioid initiation/dose change

### Step 5: Determine Diagnosis
- **Positive**: All 3 criteria met (Criterion 1 + ≥2 Criterion 2 symptoms + Criterion 3)
- **Negative**: Criteria not met; consider other diagnoses
- **Insufficient Data**: Unable to confirm Criterion 2 symptoms from available records

## Interpretation
- **Positive**: Likely diagnosis of OIC. Consider initiating or optimizing treatment including osmotic laxatives, stimulant laxatives, PAMORAs, or lubiprostone.
- **Negative**: Symptoms unlikely to be caused by OIC. Consider further assessment for other etiologies.
- **Insufficient Data**: Clinical correlation needed; obtain detailed bowel history to complete Rome IV assessment.

## How to Run
bash
python "Rome IV Diagnostic Criteria for Opioid-Induced Constipation/scripts/main.py" --patient_id <PATIENT_ID>

# With clinical assessment data (recommended when detailed symptom interview is available):
python "Rome IV Diagnostic Criteria for Opioid-Induced Constipation/scripts/main.py" --patient_id <PATIENT_ID> --clinical_data '{"spontaneous_bms_per_week": 2, "straining_pct": 0.5, "lumpy_hard_stools_pct": 0.5, "incomplete_evacuation_pct": 0.5, "anorectal_obstruction_pct": 0.0, "manual_maneuvers_pct": 0.0, "loose_stools_without_laxatives": false}'

# Clinical data fields:
#   straining_pct: float (0.0-1.0), proportion of defecations with straining
#   lumpy_hard_stools_pct: float (0.0-1.0), proportion with Bristol 1-2 stools
#   incomplete_evacuation_pct: float (0.0-1.0), proportion with incomplete evacuation
#   anorectal_obstruction_pct: float (0.0-1.0), proportion with obstruction sensation
#   manual_maneuvers_pct: float (0.0-1.0), proportion requiring manual maneuvers
#   spontaneous_bms_per_week: int, number of spontaneous BMs per week
#   loose_stools_without_laxatives: boolean, whether loose stools present without laxatives


## References
- Lacy BE, Mearin F, Chang L, et al. Bowel Disorders. Gastroenterology. 2016;150(6):1393-1407.
- Rome Foundation. Rome IV Diagnostic Criteria for Opioid-Induced Constipation.
- Sizar O, Genovese M. Opioid-Induced Constipation. StatPearls [Internet]. 2023.
- MDCalc. Rome IV Diagnostic Criteria for Opioid-Induced Constipation. https://www.mdcalc.com/calc/10274/rome-iv-diagnostic-criteria-opioid-induced-constipation