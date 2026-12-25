---
name: Fetal Biophysical Profile (BPP) Score
description: Assesses fetal well-being using five components - fetal breathing movements, gross body movements, fetal tone, amniotic fluid volume, and non-stress test (NST) - each scored 0 or 2 points for a maximum total of 10.
inputs:
  - name: fetal_breathing
    type: integer
    description: Score for fetal breathing movements (0 = absent, 2 = at least one 30-second episode in 30 minutes)
  - name: fetal_movement
    type: integer
    description: Score for gross body/limb movements (0 = less than 3 movements in 30 minutes, 2 = at least 3 movements in 30 minutes)
  - name: fetal_tone
    type: integer
    description: Score for fetal tone (0 = no extension/flexion, 2 = at least one episode of extension with return to flexion)
  - name: amniotic_fluid
    type: integer
    description: Score for amniotic fluid volume (0 = deepest vertical pocket < 2 cm, 2 = deepest vertical pocket >= 2 cm)
  - name: nst_result
    type: integer
    description: Score for non-stress test (0 = non-reactive, 2 = reactive with >= 2 accelerations in 20 minutes)
outputs:
  - name: total_bpp_score
    type: integer
    description: Total BPP score (0-10)
  - name: interpretation
    type: string
    description: Clinical interpretation of the BPP score
---

# Fetal Biophysical Profile (BPP) Score

## Description
The Fetal Biophysical Profile (BPP) is a prenatal test used to evaluate fetal well-being, particularly in pregnancies complicated by maternal conditions such as hypertension, diabetes, or other disorders that may affect placental function. It combines real-time ultrasound observation with fetal heart rate monitoring (NST) to assess five distinct parameters of fetal health.

## Clinical Use Case
- Assessment of fetal well-being in high-risk pregnancies (e.g., gestational hypertension, preeclampsia, diabetes, IUGR)
- Surveillance of pregnancies with suspected placental insufficiency
- Decision-making regarding timing of delivery in compromised pregnancies
- Typically performed from 28 weeks gestation onward

## Calculation Steps
Each of the five components is scored as either 0 or 2 points:

1. **Fetal Breathing Movements** (0 or 2 points)
   - 2 points: At least one episode of rhythmic fetal breathing lasting ≥30 seconds within a 30-minute observation period
   - 0 points: Absent or no episode meeting duration criteria

2. **Gross Body Movements** (0 or 2 points)
   - 2 points: At least 3 discrete episodes of gross body/limb movements within 30 minutes
   - 0 points: Fewer than 3 episodes

3. **Fetal Tone** (0 or 2 points)
   - 2 points: At least one episode of active extension with return to flexion of a limb or trunk
   - 0 points: No extension/flexion movement or sluggish movement

4. **Amniotic Fluid Volume** (0 or 2 points)
   - 2 points: Deepest vertical pocket of amniotic fluid ≥2 cm in two perpendicular planes
   - 0 points: Deepest vertical pocket <2 cm (oligohydramnios)

5. **Non-Stress Test (NST)** (0 or 2 points)
   - 2 points: Reactive NST (≥2 accelerations of ≥15 bpm for ≥15 seconds in 20 minutes)
   - 0 points: Non-reactive NST

**Total Score**: Sum of all 5 components (range 0–10)

## Interpretation

| Score | Interpretation | Management |
|-------|---------------|-------------|
| 8–10  | Normal fetal well-being | Continue routine surveillance; no intervention needed |
| 6     | Equivocal; possible fetal compromise | Repeat BPP in 24 hours; consider delivery if persistent |
| 4     | Abnormal; fetal compromise likely | Consider delivery; repeat testing may be considered |
| 0–2   | Severely abnormal; fetal compromise | Immediate delivery indicated |

### Special Considerations
- A score of 8/8 (without NST) is considered reassuring if all 4 ultrasound components are normal
- Oligohydramnios (amniotic fluid score = 0) warrants delivery consideration regardless of total score
- In the setting of gestational hypertension/preeclampsia, a BPP ≤6 should prompt strong consideration for delivery at term

## References
- Manning FA, et al. Fetal biophysical profile scoring: a prospective study in 1,184 high-risk patients. Am J Obstet Gynecol. 1981;140(3):289-294.
- ACOG Practice Bulletin No. 9: Antepartum Fetal Surveillance. Obstet Gynecol. 2021.
- Manning FA. Fetal assessment based on fetal biophysical profile scoring. Am J Obstet Gynecol. 2009.

## How to Run
bash
python "Fetal Biophysical Profile (BPP) Score/scripts/main.py" --patient_id <PATIENT_ID>
