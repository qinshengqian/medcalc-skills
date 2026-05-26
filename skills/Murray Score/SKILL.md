---
name: Murray Score
 description: Murray Lung Injury Score for assessing severity of acute lung injury / ARDS
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: chest_xray_score
    type: float
    description: Score for number of quadrants with alveolar consolidation (0-4)
  - name: pao2_fio2_ratio
    type: float
    description: Calculated PaO2/FiO2 ratio
  - name: pao2_fio2_score
    type: float
    description: Score based on PaO2/FiO2 ratio (0-4)
  - name: peep_score
    type: float
    description: Score based on PEEP level (0-4), N/A if not on mechanical ventilation
  - name: compliance_score
    type: float
    description: Score based on static compliance (0-4), N/A if not on mechanical ventilation
  - name: total_score
    type: float
    description: Final Murray Score (sum of component scores / number of scored components)
  - name: interpretation
    type: string
    description: Clinical interpretation of the Murray Score
---

# Murray Score (Lung Injury Score)

## Description
The Murray Score, also known as the Lung Injury Score (LIS), quantifies the severity of acute lung injury and ARDS based on four components: chest radiographic findings, hypoxemia (PaO2/FiO2 ratio), PEEP level, and respiratory system compliance.

## Clinical Use Case
Used to assess the severity of lung injury in patients with or at risk for ARDS. Helps guide treatment decisions and predict outcomes.

## Calculation Steps

### 1. Chest X-ray Score
Count the number of quadrants with alveolar consolidation:
- 0 quadrants → 0 points
- 1 quadrant → 1 point
- 2 quadrants → 2 points
- 3 quadrants → 3 points
- 4 quadrants → 4 points

### 2. PaO2/FiO2 Ratio Score
Calculate PaO2/FiO2 ratio and assign:
- ≥ 400 → 0 points
- 300–399 → 1 point
- 200–299 → 2 points
- 100–199 → 3 points
- < 100 → 4 points

### 3. PEEP Score (if on mechanical ventilation)
- ≤ 5 cm H2O → 0 points
- 6–8 cm H2O → 1 point
- 9–11 cm H2O → 2 points
- 12–14 cm H2O → 3 points
- ≥ 15 cm H2O → 4 points

### 4. Static Compliance Score (if on mechanical ventilation)
- ≥ 80 mL/cmH2O → 0 points
- 60–79 mL/cmH2O → 1 point
- 40–59 mL/cmH2O → 2 points
- 20–39 mL/cmH2O → 3 point
- ≤ 19 mL/cmH2O → 4 points

### Final Score
**Murray Score = Sum of available component scores / Number of scored components**

## Interpretation
- **0**: No lung injury
- **0.1–2.5**: Mild to moderate lung injury (ALI)
- **>2.5**: Severe lung injury (ARDS)

## References
- Murray JF, Matthay MA, Luce JM, Flick MR. An expanded definition of the adult respiratory distress syndrome. Am Rev Respir Dis. 1988;138(3):720-723.

## How to Run
bash
python "Murray Score/scripts/main.py" --patient_id <PATIENT_ID>
