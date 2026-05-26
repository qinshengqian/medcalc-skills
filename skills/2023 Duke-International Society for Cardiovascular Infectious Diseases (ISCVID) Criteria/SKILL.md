---
name: 2023 Duke-International Society for Cardiovascular Infectious Diseases (ISCVID) Criteria
description: Diagnostic criteria for infective endocarditis (IE) classifying cases as Definite, Possible, or Rejected based on major and minor criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: classification
    type: string
    description: The IE classification result (Definite IE, Possible IE, or Rejected IE).
  - name: major_criteria_met
    type: string
    description: List of major criteria satisfied.
  - name: minor_criteria_met
    type: string
    description: List of minor criteria satisfied.
---

# 2023 Duke-International Society for Cardiovascular Infectious Diseases (ISCVID) Criteria

## Description
The 2023 Duke-ISCVID Criteria update the Modified Duke Criteria for diagnosing infective endocarditis (IE). They incorporate advances in microbiologic diagnostics, imaging (including FDG PET/CT and cardiac CT), and surgical pathology to classify suspected IE cases as Definite, Possible, or Rejected.

## Clinical Use Case
Use these criteria when evaluating a patient with suspected infective endocarditis based on clinical presentation (e.g., fever, new murmur, positive blood cultures, embolic phenomena) to formally classify the diagnostic likelihood.

## Calculation Steps

### Major Criteria
**A. Microbiologic Major Criteria:**
1. Typical microorganisms (commonly causing IE) isolated from ≥2 separate blood culture sets
2. Nontypical microorganisms isolated from ≥3 separate blood culture sets
3. Positive PCR/nucleic acid-based test for *Coxiella burnetii*, *Bartonella* species, or *Tropheryma whipplei* from blood
4. *Coxiella burnetii* antiphase I IgG titer >1:800 or isolated from single blood culture
5. Indirect IFA IgG titer ≥1:800 for *Bartonella henselae* or *Bartonella quintana*

**B. Imaging Major Criteria:**
1. Echocardiography and/or cardiac CT showing vegetation, valvular/leaflet perforation, valvular/leaflet aneurysm, abscess, pseudoaneurysm, or intracardiac fistula
2. Significant new valvular regurgitation compared with prior imaging
3. New partial dehiscence of prosthetic valve
4. [18F]FDG PET/CT showing abnormal metabolic activity involving valve or prosthetic material

**C. Surgical Major Criteria:**
1. Evidence of IE by direct inspection during heart surgery without meeting major imaging criteria or subsequent histologic/microbiologic confirmation

### Minor Criteria
1. Previous history of IE
2. Prosthetic valve
3. Previous valve repair
4. Congenital heart disease
5. More than mild regurgitation or stenosis of any etiology
6. Endovascular CIED
7. Hypertrophic obstructive cardiomyopathy
8. Injection drug use
9. Fever >38.0°C
10. Vascular phenomena (arterial emboli, septic pulmonary infarcts, cerebral/splenic abscess, mycotic aneurysm, intracranial hemorrhage, conjunctival hemorrhages, Janeway lesions, purulent purpura)
11. Immunologic phenomena (positive rheumatoid factor, Osler nodes, Roth spots, immune complex-mediated glomerulonephritis)
12. Positive blood cultures for organism consistent with IE but not meeting major criterion
13. Positive culture/PCR/nucleic acid test from sterile body site other than cardiac tissue
14. Abnormal FDG PET/CT within 3 months of prosthetic implantation
15. New valvular regurgitation on auscultation (if echo unavailable)

### Classification Rules
- **Definite IE:** ≥2 major criteria OR 1 major + ≥1 minor criteria OR pathologic criteria met
- **Possible IE:** 1 major criterion alone OR 0 major + ≥1 minor criteria (with clinical suspicion)
- **Rejected IE:** No major criteria and insufficient minor criteria, or firm alternative diagnosis

## Interpretation
- **Definite IE:** High confidence diagnosis; initiate targeted antibiotic therapy and evaluate for surgical intervention.
- **Possible IE:** Intermediate likelihood; consider additional testing, repeat cultures, and empirical antibiotics if clinical suspicion remains high.
- **Rejected IE:** Low likelihood; pursue alternative diagnoses and consider stopping empirical antibiotics.

## Data Sources
- `laboratory_result`: Blood cultures, rheumatoid factor, other microbiology
- `examination_report`: Echocardiography (TTE/TEE), cardiac CT, FDG PET/CT findings
- `vital_signs`: Temperature (fever criterion)
- `diagnostic_record`: Predisposing conditions (prosthetic valve, CIED, congenital heart disease)
- `admission_record`: Physical exam findings (Janeway lesions, Osler nodes, murmurs), medical history

## How to Run
bash
python "2023 Duke-International Society for Cardiovascular Infectious Diseases (ISCVID) Criteria/scripts/main.py" --patient_id <PATIENT_ID>



## References
- Fowler VG Jr, et al. The 2023 Duke-International Society for Cardiovascular Infectious Diseases Criteria for Infective Endocarditis: Updating the Modified Duke Criteria. Clin Infect Dis. 2023;77(4):518-526.