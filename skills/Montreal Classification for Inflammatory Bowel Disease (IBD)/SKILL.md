---
name: Montreal Classification for Inflammatory Bowel Disease (IBD)
description: Classifies IBD (Crohn's Disease and Ulcerative Colitis) by disease type, extent, and severity using the Montreal classification system
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: ibd_type
    type: string
    description: Type of IBD (Crohn's Disease or Ulcerative Colitis)
  - name: extent_classification
    type: string
    description: Montreal extent classification (E1/E2/E3 for UC; L1/L2/L3/L4 for CD)
  - name: severity_classification
    type: string
    description: Montreal severity classification (S0/S1/S2/S3 for UC; B1/B2/B3/p for CD)
  - name: age_classification
    type: string
    description: Montreal age at diagnosis classification (A1/A2/A3) for Crohn's Disease
  - name: full_montreal_classification
    type: string
    description: Complete Montreal classification string
---

# Montreal Classification for Inflammatory Bowel Disease (IBD)

## Description
The Montreal Classification system standardizes the phenotypic description of IBD, including Crohn's Disease (CD) and Ulcerative Colitis (UC). It classifies disease by age at diagnosis, anatomic location, and disease behavior/severity.

## Clinical Use Case
- Establishing baseline IBD phenotype at diagnosis or flare
- Determining disease extent to guide treatment pathway selection
- Formal classification for clinical communication and research
- Assessing whether extensive disease warrants aggressive inpatient management

## Calculation Steps

### Step 1: Determine IBD Type
Identify whether the patient has Crohn's Disease (CD) or Ulcerative Colitis (UC) from diagnostic records.

### Step 2: Classify by Age at Diagnosis (CD only)
- A1: Below 16 years
- A2: Between 17 and 40 years
- A3: Above 40 years

### Step 3: Classify Disease Extent

**For Ulcerative Colitis:**
- E1: Ulcerative proctitis — inflammation limited to the rectum
- E2: Left-sided UC (distal UC) — inflammation distal to the splenic flexure
- E3: Extensive UC (pancolitis) — inflammation extends proximal to the splenic flexure

**For Crohn's Disease:**
- L1: Terminal ileum
- L2: Colon
- L3: Ileocolonic
- L4: Upper GI disease (isolated or combined modifier)

### Step 4: Classify Disease Severity/Behavior

**For Ulcerative Colitis (Severity):**
- S0: Clinical remission — no symptoms
- S1: Mild UC — ≤4 stools/day (±blood), no systemic illness, normal ESR/CRP
- S2: Moderate UC — >4 stools/day with minimal signs of systemic illness
- S3: Severe UC — ≥6 bloody stools/day plus at least one of: pulse >90 bpm, temperature >37.8°C, hemoglobin <10.5 g/dL, ESR >30 mm/hr

**For Crohn's Disease (Behavior):**
- B1: Non-stricturing, non-penetrating
- B2: Stricturing
- B3: Penetrating
- p: Perianal disease modifier

### Step 5: Compile Full Classification
Combine all components into the final Montreal classification string.

## Interpretation
- **UC E3 S3**: Extensive/pancolitis with severe activity — requires aggressive inpatient management with IV steroids, close monitoring for colectomy
- **UC E2 S2**: Left-sided moderate disease — may respond to oral/ topical therapy
- **CD A2 L3 B1**: Ileocolonic non-stricturing non-penetrating CD diagnosed age 17-40

## References
- Silverberg MS, et al. Toward an integrated clinical, molecular and serological classification of inflammatory bowel disease. Gut. 2005;54(suppl_1):ii1-ii31.
- Satsangi J, et al. The Montreal classification of inflammatory bowel disease: controversies, consensus, and implications. Gut. 2006;55(6):749-753.

## How to Run
bash
python "Montreal Classification for Inflammatory Bowel Disease (IBD)/scripts/main.py" --patient_id <PATIENT_ID>
