---
name: Brief Alcohol Withdrawal Scale (BAWS)
description: A rapid 5-item bedside tool for staging alcohol withdrawal severity based on tremor, sweats, anxiety/agitation, nausea/vomiting, and hallucinations.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: tremor_score
    type: integer
    description: Tremor severity score (0-3)
  - name: sweats_score
    type: integer
    description: Diaphoresis severity score (0-3)
  - name: anxiety_agitation_score
    type: integer
    description: Anxiety/agitation severity score (0-3)
  - name: nausea_vomiting_score
    type: integer
    description: Nausea/vomiting severity score (0-3)
  - name: hallucinations_score
    type: integer
    description: Hallucination severity score (0-3)
  - name: total_baws_score
    type: integer
    description: Total BAWS score (0-15)
  - name: severity_category
    type: string
    description: Withdrawal severity category (Mild, Moderate, or Severe)
---

# Brief Alcohol Withdrawal Scale (BAWS)

## Description
The Brief Alcohol Withdrawal Scale (BAWS) is a rapid 5-item bedside assessment tool for staging the severity of alcohol withdrawal in adult patients. It simplifies more comprehensive instruments (e.g., CIWA-Ar) into five core domains that can be quickly evaluated during clinical encounters, making it particularly suitable for emergency department and acute care settings.

## Clinical Use Case
The BAWS is used when a patient presents with suspected or confirmed alcohol withdrawal and the clinician needs a rapid, structured bedside assessment to:
- Determine current withdrawal severity
- Guide monitoring intensity decisions
- Determine whether symptom-triggered treatment is indicated
- Track symptom progression over time

It is especially useful in dual-substance withdrawal scenarios (e.g., concurrent alcohol and opioid withdrawal) where a quick alcohol-specific severity read is needed to prioritize management.

## Calculation Steps

### Item Scoring (each item scored 0–3)

**1. Tremor (0–3)**
- 0 = No tremor
- 1 = Mild (fine tremor, barely perceptible)
- 2 = Moderate (obvious tremor with arms extended)
- 3 = Severe (coarse tremor present even at rest or without arm extension)

**2. Sweats / Diaphoresis (0–3)**
- 0 = No sweating
- 1 = Mild (palms moist, slight diaphoresis)
- 2 = Moderate (beads of sweat on face or body)
- 3 = Severe (drenching sweats through clothing)

**3. Anxiety / Agitation (0–3)**
- 0 = None (calm, at ease)
- 1 = Mild (slightly anxious or restless)
- 2 = Moderate (clearly anxious, restless, fidgety)
- 3 = Severe (markedly agitated, pacing, unable to sit still)

**4. Nausea / Vomiting (0–3)**
- 0 = None
- 1 = Mild (mild nausea, mild GI discomfort or cramping)
- 2 = Moderate (moderate nausea, dry heaves)
- 3 = Severe (active vomiting)

**5. Hallucinations (0–3)**
- 0 = None
- 1 = Mild (subtle perceptual changes, peripheral shadows, mild paranoia)
- 2 = Moderate (illusions, persistent paranoid ideation)
- 3 = Severe (frank visual, auditory, or tactile hallucinations)

### Total Score
Sum all 5 item scores: Total = Tremor + Sweats + Anxiety + Nausea + Hallucinations (range 0–15)

### Severity Classification
| Score Range | Severity | Clinical Action |
|-------------|----------|----------------|
| 0–3 | Mild | Standard monitoring (q4–8h); may not require pharmacotherapy |
| 4–7 | Moderate | Close monitoring (q2–4h); symptom-triggered benzodiazepine therapy indicated |
| 8–15 | Severe | Intensive monitoring (q1–2h); active pharmacotherapy; consider ICU-level care |

## Interpretation
- **Mild (0–3):** Patient is in early/minimal withdrawal. Standard withdrawal precautions and routine monitoring are typically sufficient. Reassess if symptoms progress.
- **Moderate (4–7):** Patient has clinically significant withdrawal. Symptom-triggered treatment with benzodiazepines is recommended. Monitoring should be more frequent (every 2–4 hours) and the patient should be observed for escalation.
- **Severe (8–15):** Patient is at risk for complications including seizures and delirium tremens. Requires intensive monitoring (every 1–2 hours), active pharmacotherapy, and may need ICU-level care. Immediate physician evaluation is warranted.

## Data Source Mapping
The calculator retrieves clinical data from:
- `vital_signs` table: heart rate/pulse, blood pressure, temperature (context for autonomic arousal)
- `examination_report` table: exam_findings and intact_exam_report fields for tremor, diaphoresis, anxiety, nausea/vomiting, hallucination descriptions
- `diagnostic_record` table: for alcohol withdrawal diagnosis confirmation

## How to Run
bash
python Brief\ Alcohol\ Withdrawal\ Scale\ BAWS/scripts/main.py --patient_id <PATIENT_ID>


## References
- Brief Alcohol Withdrawal Scale derived from simplified CIWA-Ar methodology
- Sullivan JT, Sykora K, Schneiderman J, et al. Assessment of alcohol withdrawal: the revised Clinical Institute Withdrawal Assessment for Alcohol scale (CIWA-Ar). Br J Addict. 1989;84(11):1353-1357.
- Mayo-Smith MF, Beecher LH, Fischer TL, et al. Management of alcohol withdrawal delirium: an evidence-based practice guideline. Arch Intern Med. 2004;164(13):1405-1412.