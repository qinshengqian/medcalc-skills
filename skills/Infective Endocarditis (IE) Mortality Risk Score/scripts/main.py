#!/usr/bin/env python3
"""
Infective Endocarditis (IE) Mortality Risk Score Calculator

Predicts 6-month mortality in patients with infective endocarditis
based on host factors, IE characteristics, and IE complications.

Reference: Wang A, et al. J Am Heart Assoc. 2016;5(4):e003016.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import os
import re
from mymcp.manager import MCPManager


async def run_sql(manager, sql):
    """Execute a read-only SQL query via MCP and return raw result string."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return str(result) if result is not None else ""


async def compute_ie_mortality_score(patient_id: str):
    """Compute the IE Mortality Risk Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- Gather data from EHR ----

        # Patient demographics (age from examination_report)
        age_sql = f"""
        SELECT patient_age FROM examination_report
        WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL
        LIMIT 1
        """
        age_raw = await run_sql(manager, age_sql)

        # Parse age from result
        age = None
        age_match = re.search(r'"patient_age":\s*(\d+)', age_raw)
        if age_match:
            age = int(age_match.group(1))

        # Admission record for clinical history
        admit_sql = f"""
        SELECT chief_complaints, present_illness, past_medical_history,
               admission_diagnosis, physical_examination, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 1
        """
        admit_raw = await run_sql(manager, admit_sql)

        # Diagnostic records
        diag_sql = f"""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        """
        diag_raw = await run_sql(manager, diag_sql)

        # Examination reports
        exam_sql = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        """
        exam_raw = await run_sql(manager, exam_sql)

        # Laboratory results
        lab_sql = f"""
        SELECT test_item_name, test_result, comment
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        """
        lab_raw = await run_sql(manager, lab_sql)

        # ---- Combine all text for searching ----
        all_text = f"{admit_raw} {diag_raw} {exam_raw} {lab_raw}".lower()

        # ---- Score Calculation ----
        score = 0
        details = []

        # 1. Age
        if age is not None:
            if age <= 45:
                age_pts = 0
            elif 46 <= age <= 60:
                age_pts = 2
            elif 61 <= age <= 70:
                age_pts = 3
            else:
                age_pts = 4
            score += age_pts
            details.append(f"Age {age} years: +{age_pts} points")
        else:
            details.append("Age: not available, assumed 0 points")

        # 2. History of dialysis - check for negation context
        dialysis_match = re.search(r'(dialysis|esrd|end.stage.renal|hemodialysis)', all_text)
        has_dialysis = False
        if dialysis_match:
            # Check for negation within 40 chars before the match
            start = max(0, dialysis_match.start() - 40)
            context_before = all_text[start:dialysis_match.start()]
            has_dialysis = not bool(re.search(r'no\s|not\s|without\s|none|never', context_before))
        if has_dialysis:
            score += 3
            details.append("History of dialysis: +3 points")
        else:
            details.append("No history of dialysis: +0 points")

        # 3. Nosocomial IE
        has_nosocomial = bool(re.search(r'nosocomial|healthcare.associated|hospital.acquired', all_text))
        is_community = bool(re.search(r'community.onset|community.acquired', all_text))
        if has_nosocomial and not is_community:
            score += 2
            details.append("Nosocomial IE: +2 points")
        else:
            details.append("Not nosocomial IE (community-onset): +0 points")

        # 4. Prosthetic valve IE - check for negation context
        prosthetic_match = re.search(r'prosthetic.*(valve|endocarditis)', all_text)
        if prosthetic_match:
            # Check for negation within 30 chars before the match
            start = max(0, prosthetic_match.start() - 30)
            context_before = all_text[start:prosthetic_match.start()]
            has_prosthetic = not bool(re.search(r'no\s|without\s|none', context_before))
        else:
            has_prosthetic = False
        # Also check if 'native valve' is mentioned as further evidence
        is_native = bool(re.search(r'native.*(valve|aortic|endocarditis)', all_text))
        if has_prosthetic and not is_native:
            score += 1
            details.append("Prosthetic valve IE: +1 point")
        else:
            details.append("Native valve IE (not prosthetic): +0 points")

        # 5. Symptoms >1 month before admission
        has_chronic_symptoms = bool(re.search(
            r'symptoms?>\s*1\s*month|more.than.1.month|>1.month|greater.than.1.month|weeks.to.months|subacute',
            all_text
        ))
        if has_chronic_symptoms:
            score -= 1
            details.append("Symptoms >1 month: -1 point")
        else:
            details.append("Symptoms not >1 month: +0 points")

        # 6. Staphylococcus aureus
        has_staph_aureus = bool(re.search(
            r'staphylococcus.aureus|s\.\s*aureus|staph.aureus',
            all_text
        ))
        if has_staph_aureus:
            score += 1
            details.append("Staphylococcus aureus: +1 point")
        else:
            details.append("Not Staphylococcus aureus: +0 points")

        # 7. Viridans group streptococci
        has_viridans = bool(re.search(r'viridans|streptococcus.viridans', all_text))
        if has_viridans:
            score -= 2
            details.append("Viridans group streptococci: -2 points")
        else:
            details.append("Not viridans streptococci: +0 points")

        # 8. Aortic vegetation - specific pattern
        has_aortic_veg = bool(re.search(
            r'(aortic|aorta).{0,20}vegetation|vegetation.{0,20}(aortic|aorta)',
            all_text
        ))
        if has_aortic_veg:
            score += 1
            details.append("Aortic valve vegetation: +1 point")
        else:
            details.append("No aortic valve vegetation identified: +0 points")

        # 9. Mitral vegetation - require explicit mitral valve/leaflet vegetation
        # Avoid false positive from mitral inflow/E velocity near 'vegetation' in combined text
        has_mitral_veg = bool(re.search(
            r'mitral.{0,10}(valve|leaflet).{0,10}vegetation'
            r'|vegetation.{0,20}(on|of|the).{0,15}mitral.{0,10}(valve|leaflet)'
            r'|mitral.{0,5}vegetation',
            all_text
        ))
        # Exclude if only mitral inflow/E parameters are mentioned without true mitral vegetation
        if has_mitral_veg:
            mitral_veg_matches = re.findall(
                r'mitral.{0,40}vegetation|vegetation.{0,40}mitral',
                all_text
            )
            # Check if any match is a true mitral valve vegetation (not just mitral inflow + vegetation)
            true_mitral_veg = False
            for m in mitral_veg_matches:
                if not re.search(r'inflow|e.velocity|e/e|eprime', m):
                    true_mitral_veg = True
                    break
            has_mitral_veg = true_mitral_veg

        if has_mitral_veg:
            score += 1
            details.append("Mitral valve vegetation: +1 point")
        else:
            details.append("No mitral valve vegetation identified: +0 points")

        # 10. NYHA class 3 or 4 heart failure
        has_nyha_3_4 = bool(re.search(
            r'nyha.{0,10}(class.{0,5})?(iii|iv|3|4)|class.{0,5}(iii|iv).{0,10}heart',
            all_text
        ))
        if has_nyha_3_4:
            score += 3
            details.append("NYHA class 3 or 4 heart failure: +3 points")
        else:
            details.append("No NYHA class 3/4 heart failure documented: +0 points")

        # 11. Stroke (cerebral, not splenic infarct)
        has_stroke = bool(re.search(
            r'\bstroke\b|cerebrovascular|cerebral.infarct|cerebral.embol',
            all_text
        ))
        if has_stroke:
            score += 2
            details.append("Stroke: +2 points")
        else:
            details.append("No stroke: +0 points")

        # 12. Paravalvular complication (abscess) - check for negation context
        paravalvular_match = re.search(
            r'abscess|periannular|paravalvular|perivalvular|pseudoaneurysm',
            all_text
        )
        has_paravalvular = False
        if paravalvular_match:
            # Check for negation within 40 chars before the match
            start = max(0, paravalvular_match.start() - 40)
            context_before = all_text[start:paravalvular_match.start()]
            has_paravalvular = not bool(re.search(r'no\s|without\s|none|negative.for|no.evidence', context_before))
        if has_paravalvular:
            score += 2
            details.append("Paravalvular complication (abscess): +2 points")
        else:
            details.append("No paravalvular complication: +0 points")

        # 13. Persistent bacteremia
        has_persistent_bacteremia = bool(re.search(
            r'persistent.*(bacteremia|bacteraemia|positive)|ongoing.bacteremia',
            all_text
        ))
        if has_persistent_bacteremia:
            score += 2
            details.append("Persistent bacteremia: +2 points")
        else:
            details.append("No persistent bacteremia documented: +0 points")

        # 14. Surgical treatment (protective)
        # Only count if surgery was actually performed, not just planned/recommended
        has_surgery_done = bool(re.search(
            r'(underwent|performed|completed).{0,20}(surg|valve|avr)|valve.replacement.done|surgery.was.performed',
            all_text
        ))
        if has_surgery_done:
            score -= 2
            details.append("Surgical treatment performed: -2 points")
        else:
            details.append("No surgical treatment yet: +0 points")

        # ---- Interpretation ----
        if score >= 12:
            risk_category = "Very high mortality risk (>50% at 6 months)"
        elif score >= 8:
            risk_category = "High mortality risk (~30-50% at 6 months)"
        elif score >= 4:
            risk_category = "Intermediate mortality risk (~15-30% at 6 months)"
        elif score >= 0:
            risk_category = "Lower mortality risk (~5-15% at 6 months)"
        else:
            risk_category = "Lowest mortality risk (<5% at 6 months)"

        # ---- Output ----
        print("=" * 70)
        print("INFECTIVE ENDOCARDITIS (IE) MORTALITY RISK SCORE")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        if age:
            print(f"Age: {age} years")
        print(f"\n--- Scoring Breakdown ---")
        for d in details:
            print(f"  {d}")
        print(f"\n--- Results ---")
        print(f"  Total IE Mortality Risk Score: {score}")
        print(f"  Risk Category: {risk_category}")
        print("\n--- Clinical Context ---")
        print("  Key prognostic drivers include NYHA class 3-4 heart failure,")
        print("  dialysis dependence, age >70, paravalvular complications,")
        print("  and persistent bacteremia. Surgical treatment is protective (-2 pts).")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="IE Mortality Risk Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(compute_ie_mortality_score(args.patient_id))
