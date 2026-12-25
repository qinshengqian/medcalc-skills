---
name: National Pressure Ulcer Advisory Panel Staging System (NPUAP)
description: Classifies pressure injuries into stages (Stage 1, Stage 2, Stage 3, Stage 4, Unstageable, Deep Tissue Injury) based on the depth and nature of tissue involvement.
inputs:
  - name: skin_intact
    type: boolean
    description: Whether the skin over the injury site is intact (no break in skin)
  - name: non_blanchable_erythema
    type: boolean
    description: Presence of non-blanchable erythema (redness that does not blanch when pressed)
  - name: blistering
    type: boolean
    description: Presence of blistering on the injury site
  - name: partial_thickness_loss
    type: boolean
    description: Partial-thickness skin loss (dermis exposed, shallow open ulcer)
  - name: full_thickness_loss
    type: boolean
    description: Full-thickness skin loss (subcutaneous fat visible but not deeper structures)
  - name: fascia_muscle_bone_exposed
    type: boolean
    description: Full-thickness loss with exposed fascia, muscle, tendon, or bone
  - name: slough_or_eschar_obscuring
    type: boolean
    description: Slough or eschar obscuring the wound bed so that the true depth cannot be determined
  - name: deep_tissue_injury_presentation
    type: boolean
    description: Purple or maroon localized area of discolored intact skin or blood-filled blister due to damage of underlying soft tissue
  - name: warmth
    type: boolean
    description: Area is warm to touch compared to surrounding tissue
  - name: tenderness
    type: boolean
    description: Area is tender or painful
  - name: edema
    type: boolean
    description: Edema present at the injury site
  - name: consistency_change
    type: boolean
    description: Skin feels firmer or bogier than surrounding tissue
outputs:
  - name: stage
    type: string
    description: NPUAP pressure injury stage classification
  - name: description
    type: string
    description: Detailed description of the classified stage
  - name: clinical_significance
    type: string
    description: Clinical implications and recommended interventions
---

# National Pressure Ulcer Advisory Panel Staging System (NPUAP)

## Description
The NPUAP Staging System is the standard classification system used to describe the severity and depth of pressure injuries. It was updated in 2016 and classifies injuries into 6 categories based on the anatomical depth of tissue damage visible at the wound bed.

## Clinical Use Case
This staging system is used when a patient presents with a pressure injury and the clinician needs to:
- Formally classify the depth and nature of tissue involvement
- Establish the appropriate treatment pathway
- Determine wound care protocol, support surface selection, and repositioning frequency
- Communicate injury severity consistently across the care team
- Track healing or progression over time

## Calculation Steps

The NPUAP staging follows a hierarchical decision tree:

1. **Deep Tissue Pressure Injury (DTPI)**: If the area presents as a purple or maroon localized area of discolored intact skin or a blood-filled blister due to damage of underlying soft tissue from pressure or shear → Stage as DTPI

2. **Unstageable Pressure Injury**: If slough or eschar obscures the wound bed so that the full depth of tissue damage cannot be confirmed → Stage as Unstageable

3. **Stage 4 Pressure Injury**: If there is full-thickness skin and tissue loss with exposed fascia, muscle, tendon, ligament, cartilage, or bone → Stage 4

4. **Stage 3 Pressure Injury**: If there is full-thickness skin and tissue loss with visible subcutaneous fat but no exposed fascia, muscle, tendon, ligament, cartilage, or bone → Stage 3

5. **Stage 2 Pressure Injury**: If there is partial-thickness skin loss with exposed dermis (shallow open ulcer with a red-pink wound bed, no slough; or a serum-filled blister) → Stage 2

6. **Stage 1 Pressure Injury**: If there is intact skin with non-blanchable erythema of a localized area → Stage 1

**Additional considerations for Stage 1:**
- The area may be painful, firm, soft, warmer, or cooler compared to adjacent tissue
- In darkly pigmented skin, Stage 1 injuries may present with persistent non-blanchable red, blue, or purple hues

## Interpretation

| Stage | Description | Key Features | Treatment Focus |
|-------|-------------|--------------|-----------------|
| Stage 1 | Non-blanchable erythema of intact skin | Intact skin, persistent redness that doesn't blanch | Pressure redistribution, skin protection, moisture management |
| Stage 2 | Partial-thickness skin loss with exposed dermis | Shallow ulcer, no slough, may present as blister | Moisture-retentive dressing, pressure relief, protect from further injury |
| Stage 3 | Full-thickness skin loss with visible subcutaneous fat | Subcutaneous fat visible, no exposed deeper structures | Wound care, debridement if needed, pressure redistribution, nutritional support |
| Stage 4 | Full-thickness skin and tissue loss with exposed deeper structures | Fascia, muscle, tendon, ligament, cartilage, or bone exposed | Aggressive wound care, possible surgical intervention, infection prevention |
| Unstageable | Obscured full-thickness skin and tissue loss | Slough or eschar conceals true depth | Do not stage until wound bed is visible; debridement may be needed |
| DTPI | Deep tissue pressure injury | Purple/maroon intact skin or blood-filled blister | Monitor closely; may evolve rapidly; protect area from additional pressure |

## References
- NPUAP. National Pressure Ulcer Advisory Panel (NPUAP) announces a change in terminology from pressure ulcer to pressure injury and updates the stages of pressure injury. 2016.
- Edsberg LE, Black JM, Goldberg M, McNichol L, Moore L, Sieggreen M. Revised National Pressure Ulcer Advisory Panel Pressure Injury Staging System: Revised Pressure Injury Staging System. J Wound Ostomy Continence Nurs. 2016;43(6):585-597.

## How to Run

python National Pressure Ulcer Advisory Panel Staging System NPUAP/scripts/main.py --patient_id <PATIENT_ID>
