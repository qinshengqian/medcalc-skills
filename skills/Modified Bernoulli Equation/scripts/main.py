import argparse
import asyncio
import os
import re
import json
from mymcp.manager import MCPManager


def extract_findings(result_raw):
    """Parse the MCP result and extract exam findings + conclusion text."""
    parsed = None
    if isinstance(result_raw, str):
        try:
            parsed = json.loads(result_raw)
        except (json.JSONDecodeError, TypeError):
            return result_raw
    elif isinstance(result_raw, (list, dict)):
        parsed = result_raw
    else:
        return str(result_raw)

    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list) and len(inner) > 0:
                row = inner[0]
                if isinstance(row, dict):
                    return (row.get("exam_findings", "") + " " + row.get("exam_conclusion", "")).strip()
            elif isinstance(inner, dict):
                return (inner.get("exam_findings", "") + " " + inner.get("exam_conclusion", "")).strip()
        elif isinstance(first, dict):
            return (first.get("exam_findings", "") + " " + first.get("exam_conclusion", "")).strip()
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list) and len(inner) > 0:
                row = inner[0]
                if isinstance(row, dict):
                    return (row.get("exam_findings", "") + " " + row.get("exam_conclusion", "")).strip()
            elif isinstance(inner, dict):
                return (inner.get("exam_findings", "") + " " + inner.get("exam_conclusion", "")).strip()
        else:
            return (parsed.get("exam_findings", "") + " " + parsed.get("exam_conclusion", "")).strip()

    return str(parsed)


async def main():
    parser = argparse.ArgumentParser(description="Modified Bernoulli Equation Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query the echo report for velocities
    sql_query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%echo%' OR exam_item_name ILIKE '%echo%')
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    combined = extract_findings(result)

    if not combined or len(combined) < 10:
        print(f"Could not extract echo findings for patient {patient_id}.")
        print(f"Raw result: {result}")
        await manager.cleanup()
        return

    # --- Extract TR maximal velocity FIRST (before aortic) to avoid mis-parsing ---
    v_tr = None
    patterns_tr = [
        r"tricuspid\s+regurgitation[^;.]*?peak\s+jet\s+velocity\s+([\d.]+)\s*m/s",
        r"TR[^;.]*?peak\s+jet\s+velocity\s+([\d.]+)\s*m/s",
        r"tricuspid\s+regurgitation[^;.]*?velocity\s+([\d.]+)\s*m/s",
        r"TR\s+(?:maximal\s+)?velocity\s+([\d.]+)\s*m/s",
        r"TR\s+Vmax\s+([\d.]+)",
        r"tricuspid\s+(?:regurgitant?\s+)?(?:jet\s+)?(?:maximal\s+)?velocity\s+([\d.]+)\s*m/s",
        r"TR\s+max\s+velocity\s+([\d.]+)",
    ]
    tr_match_span = None
    for pattern in patterns_tr:
        match = re.search(pattern, combined, re.IGNORECASE)
        if match:
            v_tr = float(match.group(1))
            tr_match_span = match.span()
            break

    # --- Extract estimated right atrial pressure ---
    rap = None
    patterns_rap = [
        r"estimated\s+right\s+atrial\s+pressure\s+([\d.]+)\s*mmHg",
        r"RA\s+pressure\s+(?:estimated\s+)?([\d.]+)",
        r"RAP\s+([\d.]+)",
        r"right\s+atrial\s+pressure\s+([\d.]+)",
        r"estimated\s+RAP\s+([\d.]+)",
    ]
    for pattern in patterns_rap:
        match = re.search(pattern, combined, re.IGNORECASE)
        if match:
            rap = float(match.group(1))
            break

    # --- Remove TR section from text before searching for aortic velocities ---
    # This prevents the aortic regex from matching 'peak jet velocity' in the TR context
    search_text = combined
    if tr_match_span:
        search_text = combined[:tr_match_span[0]] + combined[tr_match_span[1]:]

    # --- Extract peak aortic jet velocity ---
    v2 = None
    patterns_v2 = [
        r"peak\s+aortic\s+(?:jet\s+)?velocity\s+([\d.]+)\s*m/s",
        r"aortic\s+valve[^;.]*?peak\s+(?:jet\s+)?velocity\s+([\d.]+)\s*m/s",
        r"aortic\s+(?:jet\s+)?Vmax\s+([\d.]+)",
        r"AV\s+Vmax\s+([\d.]+)",
    ]
    for pattern in patterns_v2:
        match = re.search(pattern, search_text, re.IGNORECASE)
        if match:
            v2 = float(match.group(1))
            break

    # --- Extract pre-stenotic (proximal/LVOT) velocity ---
    v1 = None
    patterns_v1 = [
        r"pre-stenotic\s+velocity\s+([\d.]+)\s*m/s",
        r"pre-stenotic\s+V1\s+([\d.]+)",
        r"proximal\s+velocity\s+([\d.]+)\s*m/s",
        r"LVOT\s+(?:peak\s+)?velocity\s+([\d.]+)\s*m/s",
    ]
    for pattern in patterns_v1:
        match = re.search(pattern, search_text, re.IGNORECASE)
        if match:
            v1 = float(match.group(1))
            break

    # --- Extract mean velocity (for mean gradient via direct Modified Bernoulli) ---
    v_mean = None
    patterns_vmean = [
        r"mean\s+velocity\s+([\d.]+)\s*m/s",
        r"mean\s+jet\s+velocity\s+([\d.]+)\s*m/s",
        r"Vmean\s+([\d.]+)",
    ]
    for pattern in patterns_vmean:
        match = re.search(pattern, search_text, re.IGNORECASE)
        if match:
            v_mean = float(match.group(1))
            break

    if v2 is None and v_tr is None:
        print(f"Could not find any Doppler velocity in echo report for patient {patient_id}.")
        print(f"Extracted text: {combined[:500]}")
        await manager.cleanup()
        return

    print(f"=" * 65)
    print(f"Modified Bernoulli Equation - Transvalvular Pressure Gradients")
    print(f"=" * 65)
    print(f"Patient ID: {patient_id}")
    print(f"")

    # ============================================================
    # SECTION 1: Aortic Stenosis Gradients (only if v2 available)
    # ============================================================
    if v2 is not None:
        if v1 is not None and v1 > 0:
            use_extended = True
            peak_gradient = 4 * (v2 ** 2 - v1 ** 2)
        else:
            use_extended = False
            peak_gradient = 4 * (v2 ** 2)

        if v_mean is not None and v_mean > 0:
            mean_gradient_direct = 4 * (v_mean ** 2)
            use_direct_mean = True
        else:
            mean_gradient_direct = None
            use_direct_mean = False

        mean_gradient_empirical = 0.64 * peak_gradient
        mean_gradient = mean_gradient_direct if use_direct_mean else mean_gradient_empirical

        print(f"--- Aortic Stenosis Gradients ---")
        print(f"  Peak aortic jet velocity (v2): {v2} m/s")
        if use_extended:
            print(f"  Pre-stenotic velocity (v1):    {v1} m/s")
            print(f"")
            print(f"  Extended Modified Bernoulli: DeltaP = 4 x (v2^2 - v1^2)")
            print(f"  DeltaP_peak = 4 x ({v2}^2 - {v1}^2)")
            print(f"  DeltaP_peak = 4 x ({v2**2:.2f} - {v1**2:.2f})")
            print(f"  DeltaP_peak = 4 x {v2**2 - v1**2:.2f}")
        else:
            print(f"")
            print(f"  Simplified Modified Bernoulli: DeltaP = 4v^2")
            print(f"  DeltaP_peak = 4 x ({v2})^2")
            print(f"  DeltaP_peak = 4 x {v2**2:.2f}")
        print(f"  DeltaP_peak = {peak_gradient:.2f} mmHg")
        print(f"")
        if use_direct_mean:
            print(f"  Mean Gradient (direct from mean velocity):")
            print(f"  Mean velocity = {v_mean} m/s")
            print(f"  DeltaP_mean = 4 x ({v_mean})^2")
            print(f"  DeltaP_mean = 4 x {v_mean**2:.2f}")
            print(f"  DeltaP_mean = {mean_gradient_direct:.2f} mmHg")
        else:
            print(f"  Estimated Mean Gradient = 0.64 x Peak DeltaP")
            print(f"  Mean DeltaP = 0.64 x {peak_gradient:.2f}")
        print(f"  Mean DeltaP = {mean_gradient:.2f} mmHg")
        print(f"")
        print(f"  Aortic Stenosis Results:")
        print(f"    Peak instantaneous gradient = {peak_gradient:.1f} mmHg")
        print(f"    Mean gradient               = {mean_gradient:.1f} mmHg")
        if use_direct_mean:
            print(f"    (Empirical estimate for ref) = {mean_gradient_empirical:.1f} mmHg")

        if mean_gradient < 20:
            severity_by_mean = "Mild"
        elif mean_gradient < 40:
            severity_by_mean = "Moderate"
        else:
            severity_by_mean = "Severe"

        if peak_gradient < 25:
            severity_by_peak = "Mild"
        elif peak_gradient < 40:
            severity_by_peak = "Moderate"
        else:
            severity_by_peak = "Severe"

        print(f"")
        print(f"  AS Gradient Classification:")
        print(f"    By peak gradient ({peak_gradient:.1f} mmHg): {severity_by_peak}")
        print(f"    By mean gradient ({mean_gradient:.1f} mmHg): {severity_by_mean}")
    else:
        print(f"--- Aortic Stenosis Gradients ---")
        print(f"  Peak aortic jet velocity not found in echo report; skipping aortic gradient calculation.")

    # ============================================================
    # SECTION 2: Tricuspid Regurgitation Gradient & RVSP
    # ============================================================
    if v_tr is not None:
        tr_gradient = 4 * (v_tr ** 2)
        print(f"")
        print(f"--- Tricuspid Regurgitation Gradient ---")
        print(f"  TR maximal velocity: {v_tr} m/s")
        print(f"  DeltaP_TR = 4 x v^2")
        print(f"  DeltaP_TR = 4 x ({v_tr})^2")
        print(f"  DeltaP_TR = 4 x {v_tr**2:.2f}")
        print(f"  DeltaP_TR = {tr_gradient:.2f} mmHg")
        print(f"")

        if rap is not None:
            rvsp = tr_gradient + rap
            print(f"  Estimated Right Atrial Pressure: {rap} mmHg")
            print(f"  RVSP = TR gradient + RA pressure")
            print(f"  RVSP = {tr_gradient:.2f} + {rap}")
            print(f"  RVSP = {rvsp:.1f} mmHg")
            print(f"")
            if rvsp > 50:
                print(f"  Elevated pulmonary pressures (RVSP > 50 mmHg) --")
                print(f"    consistent with significant pulmonary hypertension.")
            elif rvsp > 35:
                print(f"  Mildly elevated pulmonary pressures.")
            else:
                print(f"  Pulmonary pressures within normal range.")
        else:
            print(f"  RA pressure not available; cannot estimate RVSP.")
            print(f"  TR gradient alone = {tr_gradient:.2f} mmHg")

    print(f"")
    print(f"  Mean gradient thresholds (2017 ESC / 2020 ACC-AHA):")
    print(f"    Mild:     < 20 mmHg")
    print(f"    Moderate: 20-39 mmHg")
    print(f"    Severe:   >= 40 mmHg")
    print(f"=" * 65)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
