---
name: Neonatal Early-Onset Sepsis Calculator
description: Calculates neonatal early-onset sepsis risk based on maternal intrapartum risk factors including gestational age, maternal temperature, duration of rupture of membranes, GBS status, and intrapartum antibiotic coverage.
inputs:
  - name: gestational_age_weeks
    type: integer
    description: Gestational age in completed weeks (must be >= 34 weeks)
  - name: gestational_age_days
    type: integer
    description: Additional days beyond completed weeks (0-6)
  - name: maternal_temperature_f
    type: float
    description: Highest maternal antepartum temperature in Fahrenheit
  - name: rom_duration_hours
    type: float
    description: Duration of rupture of membranes in hours
  - name: maternal_gbs_status
    type: string
    description: Maternal GBS status - one of 'Negative', 'Positive', or 'Unknown'
  - name: intrapartum_antibiotics
    type: string
    description: Type of intrapartum antibiotics - one of 'Broad-spectrum >4 hrs prior to birth', 'Broad-spectrum 2-3.9 hrs prior to birth', 'GBS-specific >2 hrs prior to birth', or 'No antibiotics or any antibiotics <2 hrs prior to birth'
outputs:
  - name: eos_risk_category
    type: string
    description: Risk category (High Risk, Moderate Risk, or Low Risk)
  - name: sepsis_probability_per_1000
    type: float
    description: Estimated probability of early-onset sepsis per 1000 live births
  - name: recommended_management
    type: string
    description: Recommended management based on risk stratification
---

# Neonatal Early-Onset Sepsis Calculator

## Description
The Neonatal Early-Onset Sepsis (EOS) Calculator (also known as the Kaiser Permanente EOS Calculator) is a multivariate risk prediction tool designed to estimate the probability of early-onset sepsis in newborns born at ≥34 weeks gestation. It uses maternal intrapartum risk factors to stratify infants into risk categories and guide clinical decision-making regarding sepsis evaluation and empiric antibiotic treatment.

## Clinical Use Case
This calculator is used in the clinical setting when a newborn (typically within the first 72 hours of life) presents with or without clinical signs of infection, and the clinician needs to determine whether to perform a sepsis workup (blood culture, CBC) and/or initiate empiric antibiotics. It is particularly useful for:
- Term and late preterm infants (≥34 weeks gestation)
- Infants with maternal risk factors such as intrapartum fever, prolonged rupture of membranes, unknown GBS status, or inadequate intrapartum antibiotic prophylaxis
- Guiding decisions about observation vs. intervention in well-appearing or mildly symptomatic neonates

## Calculation Steps
1. **Determine gestational age**: Must be ≥34 weeks. Earlier gestational age increases baseline risk.
2. **Assess maternal temperature**: Highest intrapartum temperature ≥38.0°C (100.4°F) is a significant risk factor; temperature ≥39.0°C (102.2°F) further elevates risk.
3. **Evaluate duration of rupture of membranes (ROM)**: ROM ≥18 hours is a risk factor for ascending infection.
4. **Check maternal GBS status**: Unknown or positive GBS status increases risk.
5. **Review intrapartum antibiotic coverage**: No antibiotics or antibiotics given <2 hours before delivery are considered inadequate prophylaxis.
6. **Combine risk factors**: The multivariate model combines all factors to produce an estimated probability of EOS per 1000 live births.
7. **Stratify into risk category**:
   - **High Risk**: Multiple major risk factors present (e.g., maternal fever + prolonged ROM + unknown GBS + inadequate antibiotics) → Recommend empiric antibiotics and blood culture
   - **Moderate Risk**: Some risk factors present → Recommend blood culture and enhanced observation with vitals every 4 hours
   - **Low Risk**: No or minimal risk factors → Routine observation with standard vitals

## Interpretation
- The calculator uses the CDC national baseline incidence of early-onset sepsis (0.5/1000 live births) unless adjusted for local incidence.
- **Sepsis probability ≥4.1/1000**: Consider empiric antibiotics and NICU evaluation
- **Sepsis probability 2.0-4.0/1000**: Obtain blood culture, observe with vitals every 4 hours
- **Sepsis probability <2.0/1000**: Routine observation; no blood culture or antibiotics needed if clinically well
- Clinical judgment should always supplement calculator results. An ill-appearing infant should receive full sepsis evaluation regardless of calculated risk.

## How to Run
bash
python Neonatal Early-Onset Sepsis Calculator/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Puopolo KM, Draper D, Wi S, et al. Estimating the probability of neonatal early-onset infection on the basis of maternal risk factors. Pediatrics. 2011;128(5):e1155-e1163.
2. Kuzniewicz MW, Puopolo KM, Fischer A, et al. A quantitative, risk-based approach to the management of neonatal early-onset sepsis. JAMA Pediatr. 2017;171(4):365-371.
3. Kuzniewicz MW, Mukai T, Walsh EM, et al. Update to the Neonatal Early-Onset Sepsis Calculator. Pediatrics. 2024;154(4):e2023065267.
4. CDC baseline incidence: 0.5/1000 live births for early-onset sepsis.