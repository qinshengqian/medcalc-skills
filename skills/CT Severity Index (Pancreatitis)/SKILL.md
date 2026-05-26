---
name: CT Severity Index (Pancreatitis)
description: Calculates the Balthazar CT Severity Index (CTSI) for acute pancreatitis based on CT imaging findings of pancreatic inflammation and necrosis.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for CT imaging reports.
outputs:
  - name: inflammation_grade
    type: string
    description: Balthazar inflammation grade (A-E)
  - name: inflammation_score
    type: integer
    description: Numeric score for pancreatic inflammation (0-4)
  - name: necrosis_percentage
    type: string
    description: Estimated percentage of pancreatic necrosis
  - name: necrosis_score
    type: integer
    description: Numeric score for pancreatic necrosis (0-6)
  - name: ctsi_score
    type: integer
    description: Total CT Severity Index score (0-10)
  - name: severity_category
    type: string
    description: Severity category based on CTSI (Mild/Moderate/Severe)
---

# CT Severity Index (Pancreatitis)

## Description
The CT Severity Index (CTSI), also known as the Balthazar Score, is a validated scoring system that uses contrast-enhanced CT findings to assess the severity of acute pancreatitis. It combines an assessment of pancreatic/peripancreatic inflammation with the degree of pancreatic necrosis to provide a composite score predictive of morbidity and mortality.

## Clinical Use Case
Used in acute pancreatitis when a contrast-enhanced CT of the abdomen is available (typically after 48-72 hours of symptom onset, or earlier if clinical concern for severe disease). Helps stratify patients into risk categories for complications and mortality, guiding decisions about ICU admission, need for intervention, and specialist consultation.

## Calculation Steps

### Step 1: Pancreatic Inflammation Grade
Assess the degree of pancreatic and peripancreatic inflammation on CT:
- **Grade A (0 points)**: Normal pancreas
- **Grade B (1 point)**: Focal or diffuse enlargement of the pancreas (including contour irregularity, nonhomogeneous attenuation)
- **Grade C (2 points)**: Pancreatic gland abnormalities plus peripancreatic inflammation (stranding, haziness)
- **Grade D (3 points)**: Single peripancreatic fluid collection
- **Grade E (4 points)**: Two or more peripancreatic fluid collections and/or presence of gas in or adjacent to the pancreas

### Step 2: Pancreatic Necrosis Score
Assess the extent of nonenhancing pancreatic parenchyma on contrast-enhanced CT:
- **No necrosis (0 points)**: Normal enhancement throughout
- **≤30% necrosis (2 points)**: Up to one-third of the gland nonenhancing
- **30-50% necrosis (4 points)**: One-third to one-half of the gland nonenhancing
- **>50% necrosis (6 points)**: More than half of the gland nonenhancing

### Step 3: Calculate CTSI
CTSI = Inflammation Score + Necrosis Score (range 0-10)

## Interpretation
- **CTSI 0-3**: Mild disease — low morbidity and mortality; usually self-limited
- **CTSI 4-6**: Moderate disease — intermediate risk of complications
- **CTSI 7-10**: Severe disease — high morbidity (~17% mortality), high likelihood of local complications (abscess, pseudocyst, necrosis), frequently requires ICU care and possible intervention

## References
- Balthazar EJ, Robinson DL, Megibow AJ, Ranson JH. Acute pancreatitis: value of CT in establishing prognosis. Radiology. 1990;174(2):331-336.
- Balthazar EJ. Acute pancreatitis: assessment of severity with clinical and CT evaluation. Radiology. 2002;223(3):603-613.
- Mortele KJ, Wiesner W, Intriere L, et al. A modified CT severity index for evaluating acute pancreatitis. AJR Am J Roentgenol. 2004;183(5):1261-1265.

## How to Run

python "CT Severity Index (Pancreatitis)/scripts/main.py" --patient_id <PATIENT_ID>
