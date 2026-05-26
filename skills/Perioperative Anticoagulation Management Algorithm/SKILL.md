---
name: Perioperative Anticoagulation Management Algorithm
description: Dual-pathway algorithm for perioperative anticoagulation management. Pathway A manages patients on chronic anticoagulation (hold/restart/bridging). Pathway B manages non-anticoagulated surgical patients needing VTE prophylaxis initiation (timing, agent, dose, duration).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: pathway
    type: string
    description: Which pathway applies (A=chronic anticoagulation, B=VTE prophylaxis initiation)
  - name: crcl
    type: float
    description: Calculated creatinine clearance (Cockcroft-Gault)
  - name: cha2ds2_vasc_score
    type: integer
    description: CHA2DS2-VASc score for atrial fibrillation stroke risk (Pathway A)
  - name: hold_time
    type: string
    description: Recommended duration to hold anticoagulant before surgery (Pathway A)
  - name: restart_time
    type: string
    description: Recommended timing to restart anticoagulant after surgery (Pathway A)
  - name: bridging_recommendation
    type: string
    description: Whether heparin bridging is recommended during anticoagulant interruption (Pathway A)
  - name: preop_prophylaxis
    type: string
    description: Preoperative prophylaxis recommendation (Pathway B)
  - name: preop_agent
    type: string
    description: Recommended preoperative prophylactic agent (Pathway B)
  - name: preop_dose
    type: string
    description: Recommended preoperative prophylactic dose (Pathway B)
  - name: preop_timing
    type: string
    description: Preoperative prophylaxis timing instructions (Pathway B)
  - name: postop_agent
    type: string
    description: Recommended postoperative prophylactic agent (Pathway B)
  - name: postop_dose
    type: string
    description: Recommended postoperative prophylactic dose (Pathway B)
  - name: postop_timing
    type: string
    description: Postoperative prophylaxis resumption timing (Pathway B)
  - name: postop_duration
    type: string
    description: Recommended duration of postoperative prophylaxis (Pathway B)
---

# Perioperative Anticoagulation Management Algorithm

## Description
Dual-pathway algorithm for perioperative anticoagulation management:
- **Pathway A**: Patients on chronic anticoagulation (warfarin/DOACs) requiring perioperative hold times, restart timing, and bridging decisions.
- **Pathway B**: Non-anticoagulated surgical patients requiring VTE prophylaxis initiation, including agent selection, dose, timing, and duration based on thrombosis risk (Caprini), bleeding risk (VTE-BLEED), surgery type, cast immobilization, and renal function.

## Clinical Use Case
- **Pathway A**: AF/VTE patients on chronic anticoagulation undergoing surgery
- **Pathway B**: Surgical patients not on chronic anticoagulation who need VTE prophylaxis decisions, especially those with multiple risk factors (fracture, cast, obesity, advanced age)

## Calculation Steps

### Step 1: Determine Renal Function (Both Pathways)
Cockcroft-Gault equation: CrCl = (140 - age) × weight / (72 × Cr) [×0.85 if female]

### Step 2: Identify Pathway
- If patient on chronic anticoagulation → Pathway A
- If not on chronic anticoagulation → Pathway B

### Pathway A: Chronic Anticoagulation Management
1. Calculate CHA2DS2-VASc (negation-aware matching)
2. Determine surgery bleeding risk (Low/Moderate/High)
3. Determine hold time per 2022 CHEST guidelines (DOAC-specific, CrCl-dependent)
4. Determine restart time (48-72h for low/moderate risk; ≥72h for high risk)
5. Determine bridging need (NOT recommended for DOACs; consider for warfarin if CHA2DS2-VASc≥7 or other high-risk indicators)

### Pathway B: VTE Prophylaxis Initiation
1. Assess VTE risk using Caprini score (integrated from prior calculation)
2. Assess bleeding risk using VTE-BLEED score (integrated from prior calculation)
3. Determine surgery bleeding risk category
4. Determine cast immobilization status
5. Determine anesthesia type (general vs neuraxial)
6. Recommend preoperative prophylaxis (agent, dose, timing)
7. Recommend postoperative prophylaxis (agent, dose, timing, duration)
8. Address extended prophylaxis needs based on risk stratification

### Preoperative Timing (Pathway B)
- Caprini ≥5: Start pharmacologic prophylaxis preoperatively
  - Give evening dose at least 12 hours before surgery
  - Hold morning dose on day of surgery
  - General anesthesia: no neuraxial constraints
  - CrCl ≥30: Enoxaparin 40 mg SC daily
  - CrCl <30: UFH 5000 units SC q8h

### Postoperative Timing (Pathway B)
- Resume 12-24 hours post-op if hemostasis secure
- Caprini ≥9 (very high): Extended prophylaxis 28-35 days
- Caprini 5-8 (high): 10-14 days minimum, consider extended to 28-35 days with cast/surgery
- Transition to oral agent (apixaban 2.5 mg BID or rivaroxaban 10 mg daily) at discharge

## Interpretation
- The algorithm automatically selects the appropriate pathway based on anticoagulation status
- Caprini-based VTE risk drives prophylaxis intensity and duration
- VTE-BLEED score and surgery bleeding risk inform safety of pharmacologic approach
- Cast immobilization and anesthesia type are factored into timing and duration
- Negation-aware text matching prevents false positive comorbidity detection

## References
1. Douketis JD, et al. Perioperative Management of Antithrombotic Therapy: CHEST Guideline. Chest. 2022;162(5):e251-e305.
2. Doherty JU, et al. 2017 ACC Expert Consensus Decision Pathway for Periprocedural Management of Anticoagulation. JACC. 2017;69(7):871-898.
3. Caprini JA. Risk assessment as a guide for the prevention of the many faces of venous thromboembolism. Am J Surg. 2010;199(1S):S3-S10.
4. Pallin DJ, et al. Multicenter Validation of the TRiP(cast) Score for VTE Risk Following Cast Immobilization. Acad Emerg Med. 2022.
5. Kooiman J, et al. The VTE-BLEED Score for Predicting Major Bleeding in Patients with VTE. J Thromb Haemost. 2016.
6. AAOS Clinical Practice Guideline: Preventing Venous Thromboembolic Disease in Patients Undergoing Elective Hip and Knee Arthroplasty. 2022.

## How to Run
bash
python "Perioperative Anticoagulation Management Algorithm/scripts/main.py" --patient_id <PATIENT_ID>
