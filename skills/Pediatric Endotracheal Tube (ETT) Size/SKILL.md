---
name: Pediatric Endotracheal Tube (ETT) Size
description: Calculates the appropriate endotracheal tube size and insertion depth for pediatric patients based on age, using standard pediatric anesthesia formulas.
inputs:
  - name: age
    type: integer
    description: Age of the pediatric patient in years
outputs:
  - name: uncuffed_ett_size
    type: float
    description: Recommended uncuffed endotracheal tube internal diameter in mm
  - name: cuffed_ett_size
    type: float
    description: Recommended cuffed endotracheal tube internal diameter in mm
  - name: ett_depth
    type: float
    description: Recommended endotracheal tube insertion depth (oral) in cm
---

# Pediatric Endotracheal Tube (ETT) Size

## Description
This calculator determines the appropriate endotracheal tube (ETT) size and insertion depth for pediatric patients based on age. It uses the classic age-based formulas widely accepted in pediatric anesthesia and emergency medicine.

## Clinical Use Case
Used when intubating pediatric patients (ages 1-12 years) to select the correct ETT size, preventing airway trauma from oversized tubes or inadequate ventilation from undersized tubes. Essential in emergency departments, operating rooms, and intensive care units.

## Calculation Steps
1. **Uncuffed ETT Internal Diameter (mm)**: `(Age / 4) + 4`
2. **Cuffed ETT Internal Diameter (mm)**: `(Age / 4) + 3.5`
3. **ETT Insertion Depth - Oral (cm)**: `(Age / 2) + 12`

Note: For children < 1 year, a uncuffed ETT of 3.0-3.5 mm is typically used. For neonates, 3.0 mm is standard.

## Interpretation
- **Uncuffed ETT**: Traditionally used for children < 8 years due to the narrowest portion of the pediatric airway being at the cricoid ring (subglottic area).
- **Cuffed ETT**: Increasingly used even in young children with proper cuff pressure monitoring; provides better seal for positive pressure ventilation.
- **ETT Depth**: Guides how far to advance the tube orally to ensure proper positioning at the mid-tracheal level.
- Always have tubes one size larger and one size smaller available.
- Confirm placement with capnography and bilateral breath sounds.

## References
- Motoyama EK, Davis PJ. Smith's Anesthesia for Infants and Children. 8th ed.
- Advanced Pediatric Life Support (APLS) guidelines
- Broselow-Luten color-coded system for pediatric resuscitation

## How to Run
bash
python "Pediatric Endotracheal Tube (ETT) Size/scripts/main.py" --patient_id <PATIENT_ID>
