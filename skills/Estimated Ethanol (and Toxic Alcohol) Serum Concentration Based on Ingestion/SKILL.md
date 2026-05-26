---
name: Estimated Ethanol (and Toxic Alcohol) Serum Concentration Based on Ingestion
description: Estimates maximal predicted serum concentration of ethanol or toxic alcohols (methanol, ethylene glycol, diethylene glycol) based on volume and concentration ingested, assuming a 0.6 L/kg volume of distribution.
inputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: alcohol_type
    type: string
    description: Type of alcohol ingested (Ethanol, Methanol, Ethylene glycol, Diethylene glycol)
  - name: concentration_percent
    type: float
    description: Concentration of the ingested product as a percentage (e.g., 95 for 95%)
  - name: amount_ingested_mL
    type: float
    description: Volume of alcohol ingested in milliliters
outputs:
  - name: estimated_concentration_mmolL
    type: float
    description: Estimated serum concentration in mmol/L
  - name: estimated_concentration_mgdL
    type: float
    description: Estimated serum concentration in mg/dL
---

# Estimated Ethanol (and Toxic Alcohol) Serum Concentration Based on Ingestion

## Description
This calculator estimates the maximal predicted serum concentration of alcohol (ethanol, methanol, ethylene glycol, or diethylene glycol) based on the volume and concentration ingested. It assumes a volume of distribution of 0.6 L/kg, which corresponds to total body water.

## Clinical Use Case
Used in emergency and toxicology settings when a patient presents with a known or suspected ingestion of a toxic alcohol. It helps clinicians:
- Estimate the expected peak serum concentration from the reported ingestion
- Compare the estimated concentration against measured levels to assess consistency
- Guide treatment decisions including antidote administration (fomepizole or ethanol) and hemodialysis planning
- Evaluate whether the reported ingestion accounts for the clinical picture or if additional/ongoing exposure should be considered

## Calculation Steps
1. Calculate total body water (volume of distribution): Vd = weight_kg × 0.6 L/kg
2. Calculate mass of pure alcohol ingested: mass (g) = volume_ingested (mL) × (concentration_% / 100) × density (g/mL)
3. Convert mass to moles: moles = mass (g) / molecular_weight (g/mol)
4. Calculate estimated serum concentration in mmol/L: concentration = (moles / Vd) × 1000
5. Convert to mg/dL using molecular weight: concentration_mg/dL = concentration_mmol/L × molecular_weight / 10

### Molecular Weights and Densities
| Alcohol Type | Molecular Weight (g/mol) | Density (g/mL) |
|---|---|---|
| Ethanol | 46.07 | 0.789 |
| Methanol | 32.04 | 0.792 |
| Ethylene glycol | 62.07 | 1.113 |
| Diethylene glycol | 106.12 | 1.118 |

## Interpretation
- The calculated value represents the **theoretical maximum** serum concentration assuming complete absorption and no metabolism or elimination.
- If the measured serum concentration is **significantly lower** than the estimated value, this may indicate: (a) significant metabolism has occurred, (b) the reported ingestion volume was overestimated, or (c) elimination (renal/exhaled) has occurred.
- If the measured serum concentration is **higher** than estimated, this may indicate: (a) the ingestion was larger than reported, (b) there was ongoing/chronic exposure, or (c) the concentration of the product was higher than stated.

### Treatment Thresholds (Brent 2009)
- **Methanol**: Concentration ≥20 mg/dL (6.2 mmol/L), OR documented recent ingestion with osmolal gap >10 mOsm/L, OR suspected ingestion with at least two of: arterial pH <7.3, serum CO2 <20 mmol/L, osmolal gap >10 mOsm/L
- **Ethylene glycol**: Concentration ≥20 mg/dL (3.2 mmol/L), OR documented ingestion with osmolal gap >10 mOsm/L, OR suspected ingestion with at least three of: arterial pH <7.3, serum CO2 <20 mmol/L, osmolal gap >10 mOsm/L, oxalate crystalluria
- **Diethylene glycol**: Immediate treatment recommended for any history of ingestion

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


The script will automatically extract weight from vital_signs, and ingestion details from admission_record for the given patient. If ingestion details are not found in the EHR, default values or user-provided values can be used.

## References
- Brent J. Fomepizole for ethylene glycol and methanol poisoning. N Engl J Med. 2009;360(21):2216-2223. PMID: 19458366.
- Howland MA. Ethanol. In: Goldfrank's Toxicologic Emergencies, 11th ed. McGraw-Hill; 2019.
- MDCalc: Estimated Ethanol (and Toxic Alcohol) Serum Concentration Based on Ingestion. https://www.mdcalc.com/calc/3813/