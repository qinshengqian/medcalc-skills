---
name: Duke Criteria for Infective Endocarditis
description: Classic Duke Criteria for classification of infective endocarditis as Definite, Possible, or Rejected based on major and minor criteria
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: classification
    type: string
    description: "Definite, Possible, or Rejected"
  - name: major_criteria_met
    type: string
    description: List of major criteria satisfied
  - name: minor_criteria_met
    type: string
    description: List of minor criteria satisfied
  - name: major_count
    type: integer
    description: Number of major criteria met
  - name: minor_count
    type: integer
    description: Number of minor criteria met
---

# Duke Criteria for Infective Endocarditis

## Description
The Duke Criteria (Durack et al., 1994) is the classic diagnostic framework for classifying infective endocarditis (IE) as Definite, Possible, or Rejected based on pathologic or clinical findings.

## Clinical Use Case
Used to systematically evaluate patients with suspected infective endocarditis by integrating microbiologic, echocardiographic, and clinical data. Essential for formal diagnosis and guiding treatment decisions including surgical referral.

## Major Criteria

### 1. Positive Blood Culture for IE
- Typical organism (viridans streptococci, S. bovis, HACEK, community-acquired S. aureus or enterococci without primary focus) from ≥2 separate blood cultures, OR
- Persistently positive blood culture: recovery of organism consistent with IE from blood cultures drawn >12 hours apart, OR all of 3 or majority of ≥4 separate cultures (first and last ≥1 hour apart)

### 2. Evidence of Endocardial Involvement
- Positive echocardiogram for IE:
  - Oscillating intracardiac mass on valve/supporting structures, OR
  - Abscess, OR
  - New partial dehiscence of prosthetic valve, OR
  - New valvular regurgitation (change in preexisting murmur alone is insufficient)

## Minor Criteria

1. **Predisposition**: Predisposing heart condition or intravenous drug use
2. **Fever**: Temperature ≥38.0°C
3. **Vascular phenomena**: Major arterial emboli, septic pulmonary infarcts, mycotic aneurysm, intracranial hemorrhage, conjunctival hemorrhages, Janeway lesions
4. **Immunologic phenomena**: Glomerulonephritis, Osler's nodes, Roth spots, positive rheumatoid factor
5. **Microbiological evidence**: Positive blood culture not meeting major criterion, or serologic evidence of active infection with organism consistent with IE

## Classification Rules

### Definite Infective Endocarditis
- **Pathologic criteria**: Microorganisms demonstrated by culture/histology in vegetation, embolized vegetation, or intracardiac abscess; OR pathologic lesions (vegetation or intracardiac abscess) confirmed by histology
- **Clinical criteria**: 2 major criteria, OR 1 major + 3 minor criteria, OR 5 minor criteria

### Possible Infective Endocarditis
- Findings consistent with IE that fall short of Definite but not Rejected (e.g., 1 major + 1 minor, or 3 minor)

### Rejected
- Firm alternate diagnosis explaining evidence of IE, OR
- Resolution of IE syndrome with ≤4 days of antibiotic therapy, OR
- No pathologic evidence of IE at surgery or autopsy after ≤4 days of antibiotic therapy

## How to Run
bash
python "Duke Criteria for Infective Endocarditis/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Durack DT, Lukes AS, Bright DK. New criteria for diagnosis of infective endocarditis: utilization of specific echocardiographic findings. Duke Endocarditis Service. Am J Med. 1994;96(3):200-209.
- Li JS, Sexton DJ, Mick N, et al. Proposed modifications to the Duke criteria for the diagnosis of infective endocarditis. Clin Infect Dis. 2000;30(4):633-638.