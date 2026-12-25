#!/usr/bin/env python3
"""
CDC/NCHS Infant Weight for Length Percentiles (< 36 months)

Calculates weight-for-length Z-score and percentile for infants from birth
to 36 months using CDC/NCHS 2000 growth chart LMS parameters.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import math
import os
import json
from datetime import datetime

from mymcp.manager import MCPManager

# CDC LMS parameters for Weight-for-Length, Boys (45.0 - 103.5 cm)
# Source: CDC/NCHS 2000 Growth Charts (wtleninf.csv)
# Format: (length_cm, L, M, S)
LMS_BOYS_WFL = [
    (45.0, 1.44903689, 2.289757735, 0.149236691),
    (45.5, 1.31794165, 2.38617219, 0.144790131),
    (46.5, 1.041730589, 2.587097922, 0.1365472),
    (47.5, 0.756615683, 2.797952593, 0.129156077),
    (48.5, 0.472617587, 3.017679791, 0.122589498),
    (49.5, 0.197455933, 3.245225583, 0.116802688),
    (50.5, -0.063272822, 3.479567767, 0.111734963),
    (51.5, -0.305663778, 3.719739648, 0.107316407),
    (52.5, -0.527210764, 3.964838222, 0.10347453),
    (53.5, -0.726356263, 4.214033476, 0.100139369),
    (54.5, -0.902380499, 4.466562625, 0.097246097),
    (55.5, -1.055126826, 4.721730669, 0.09473644),
    (56.5, -1.184933443, 4.978903744, 0.092558749),
    (57.5, -1.292531809, 5.237504753, 0.09066765),
    (58.5, -1.378973111, 5.497008915, 0.089023438),
    (59.5, -1.445563111, 5.756939907, 0.087591418),
    (60.5, -1.49380121, 6.016866693, 0.086341291),
    (61.5, -1.525332827, 6.276400575, 0.085246598),
    (62.5, -1.541839648, 6.535195541, 0.084284401),
    (63.5, -1.545098045, 6.792942366, 0.083434649),
    (64.5, -1.536863318, 7.049370425, 0.08268004),
    (65.5, -1.518786093, 7.304248994, 0.082005843),
    (66.5, -1.49249029, 7.557381995, 0.081399411),
    (67.5, -1.459487925, 7.808610136, 0.080850107),
    (68.5, -1.421167427, 8.057810266, 0.08034908),
    (69.5, -1.378835366, 8.304892397, 0.079888977),
    (70.5, -1.333634661, 8.549802669, 0.079463915),
    (71.5, -1.286605147, 8.792519752, 0.079069193),
    (72.5, -1.238665517, 9.033054944, 0.07870118),
    (73.5, -1.19066716, 9.271448675, 0.078357096),
    (74.5, -1.143316882, 9.507773605, 0.078035021),
    (75.5, -1.097263403, 9.742129356, 0.077733651),
    (76.5, -1.053083813, 9.974642178, 0.077452242),
    (77.5, -1.011294273, 10.20546331, 0.077190512),
    (78.5, -0.972360231, 10.43476723, 0.076948562),
    (79.5, -0.936705887, 10.66274993, 0.076726804),
    (80.5, -0.904722736, 10.88962699, 0.076525901),
    (81.5, -0.876777097, 11.11563177, 0.076346711),
    (82.5, -0.853216568, 11.34101346, 0.076190236),
    (83.5, -0.834375406, 11.56603512, 0.076057579),
    (84.5, -0.820578855, 11.79097176, 0.075949901),
    (85.5, -0.81214646, 12.01610828, 0.075868383),
    (86.5, -0.809394398, 12.24173753, 0.075814185),
    (87.5, -0.812636889, 12.46815824, 0.075788413),
    (88.5, -0.822186712, 12.69567298, 0.075792075),
    (89.5, -0.838354876, 12.92458613, 0.075826044),
    (90.5, -0.861449493, 13.15520182, 0.075891019),
    (91.5, -0.891773904, 13.38782185, 0.075987476),
    (92.5, -0.929617736, 13.6227442, 0.076115636),
    (93.5, -0.975268944, 13.86025986, 0.076275395),
    (94.5, -1.028990493, 14.10065234, 0.076466299),
    (95.5, -1.091024455, 14.34419522, 0.076687482),
    (96.5, -1.161574946, 14.59115139, 0.076937631),
    (97.5, -1.240820737, 14.84177007, 0.077214912),
    (98.5, -1.328879402, 15.0962879, 0.077516968),
    (99.5, -1.425809463, 15.35492729, 0.077840877),
    (100.5, -1.531575592, 15.61789822, 0.078183177),
    (101.5, -1.646081976, 15.88539464, 0.078539804),
    (102.5, -1.769082483, 16.15760201, 0.078906277),
    (103.5, -1.900221246, 16.43469418, 0.079277694),
]

# CDC LMS parameters for Weight-for-Length, Girls (45.0 - 103.5 cm)
# Source: CDC/NCHS 2000 Growth Charts (wtleninf.csv)
# Format: (length_cm, L, M, S)
LMS_GIRLS_WFL = [
    (45.0, 0.666839915, 2.305396985, 0.168969897),
    (45.5, 0.699616404, 2.403256702, 0.157654766),
    (46.5, 0.747915684, 2.606020484, 0.139389663),
    (47.5, 0.751754737, 2.817114082, 0.125837223),
    (48.5, 0.691329975, 3.035356101, 0.115888948),
    (49.5, 0.559107556, 3.259693318, 0.108648608),
    (50.5, 0.361549127, 3.48922017, 0.103402703),
    (51.5, 0.116436203, 3.723195489, 0.099599651),
    (52.5, -0.152509094, 3.961034945, 0.096830356),
    (53.5, -0.421478627, 4.202270022, 0.09480477),
    (54.5, -0.671388289, 4.446476028, 0.093323068),
    (55.5, -0.889973526, 4.693220151, 0.092246459),
    (56.5, -1.071844454, 4.942029343, 0.091473166),
    (57.5, -1.216671445, 5.192403337, 0.090923715),
    (58.5, -1.327360462, 5.443830096, 0.090532906),
    (59.5, -1.408261687, 5.69581328, 0.090246768),
    (60.5, -1.464051065, 5.947889759, 0.090021128),
    (61.5, -1.499105627, 6.199640267, 0.089820688),
    (62.5, -1.517197913, 6.450695818, 0.089618171),
    (63.5, -1.521479703, 6.700736725, 0.089393174),
    (64.5, -1.514481331, 6.949493534, 0.089131254),
    (65.5, -1.498204976, 7.196744733, 0.088822943),
    (66.5, -1.474231858, 7.442313819, 0.088462854),
    (67.5, -1.443808911, 7.686067039, 0.088048963),
    (68.5, -1.407959107, 7.92790936, 0.087581916),
    (69.5, -1.367521025, 8.167783677, 0.087064605),
    (70.5, -1.32324327, 8.405666621, 0.086501667),
    (71.5, -1.275834578, 8.641566305, 0.085899159),
    (72.5, -1.226014257, 8.875519723, 0.085264271),
    (73.5, -1.174555804, 9.107590221, 0.084605096),
    (74.5, -1.122323639, 9.337865054, 0.083930435),
    (75.5, -1.070302348, 9.566453061, 0.083249631),
    (76.5, -1.019617172, 9.793482492, 0.082572421),
    (77.5, -0.971544123, 10.01909902, 0.081908788),
    (78.5, -0.927495981, 10.24346467, 0.081268832),
    (79.5, -0.889046221, 10.46675386, 0.080662561),
    (80.5, -0.857844783, 10.6891553, 0.080099785),
    (81.5, -0.835600041, 10.91086924, 0.079589888),
    (82.5, -0.824007806, 11.13210717, 0.079141623),
    (83.5, -0.824673085, 11.35309164, 0.078762888),
    (84.5, -0.839021353, 11.57405623, 0.078460511),
    (85.5, -0.868191531, 11.79524697, 0.078240047),
    (86.5, -0.912987527, 12.0169203, 0.078105554),
    (87.5, -0.973732843, 12.23934838, 0.078059544),
    (88.5, -1.050238631, 12.46281861, 0.078102898),
    (89.5, -1.141750538, 12.68763627, 0.078234935),
    (90.5, -1.246935039, 12.9141268, 0.078453576),
    (91.5, -1.363881842, 13.1426393, 0.078755652),
    (92.5, -1.490235591, 13.37354263, 0.079137144),
    (93.5, -1.623204367, 13.60723197, 0.079593737),
    (94.5, -1.759750536, 13.84412275, 0.080121122),
    (95.5, -1.896722704, 14.08464853, 0.080715361),
    (96.5, -2.031079769, 14.32925018, 0.081372938),
    (97.5, -2.159985258, 14.57837334, 0.082090922),
    (98.5, -2.280992946, 14.8324557, 0.082866693),
    (99.5, -2.392125361, 15.09192012, 0.083697706),
    (100.5, -2.491985117, 15.35716167, 0.08458092),
    (101.5, -2.579688446, 15.62854849, 0.085512655),
    (102.5, -2.654922113, 15.90640903, 0.086487929),
    (103.5, -2.717782155, 16.19103966, 0.087500575),
]


def interpolate_lms(length_cm, lms_table):
    """Linearly interpolate L, M, S values for a given length."""
    lengths = [row[0] for row in lms_table]

    if length_cm < min(lengths) or length_cm > max(lengths):
        raise ValueError(
            f"Length {length_cm} cm is out of range "
            f"({min(lengths)}-{max(lengths)} cm) for Weight-for-Length chart"
        )

    for i in range(len(lengths) - 1):
        if lengths[i] <= length_cm <= lengths[i + 1]:
            x0, x1 = lengths[i], lengths[i + 1]
            L0, L1 = lms_table[i][1], lms_table[i + 1][1]
            M0, M1 = lms_table[i][2], lms_table[i + 1][2]
            S0, S1 = lms_table[i][3], lms_table[i + 1][3]
            break

    w = (length_cm - x0) / (x1 - x0)
    L = L0 + w * (L1 - L0)
    M = M0 + w * (M1 - M0)
    S = S0 + w * (S1 - S0)
    return L, M, S


def calculate_z_score(weight_kg, L, M, S):
    """Calculate Z-score using LMS method."""
    if L == 0:
        return math.log(weight_kg / M) / S
    else:
        return ((weight_kg / M) ** L - 1) / (L * S)


def z_to_percentile(z):
    """Convert Z-score to percentile using Abramowitz & Stegun approximation."""
    if z < -3.09:
        return 0.1
    elif z > 3.09:
        return 99.9

    t = 1.0 / (1.0 + 0.2316419 * abs(z))
    poly = t * (
        0.319381530
        + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429)))
    )
    cdf = 1.0 - (1.0 / math.sqrt(2.0 * math.pi)) * math.exp(-z * z / 2.0) * poly
    if z < 0:
        cdf = 1.0 - cdf
    return round(cdf * 100, 1)


def compute_weight_for_length_percentile(sex, length_cm, weight_kg):
    """
    Compute CDC/NCHS Infant Weight-for-Length percentile.

    Args:
        sex: 'Male' or 'Female'
        length_cm: Recumbent length in centimeters
        weight_kg: Weight in kilograms

    Returns:
        dict with z_score and percentile
    """
    if sex.lower() in ('male', 'm', '1'):
        lms_table = LMS_BOYS_WFL
    elif sex.lower() in ('female', 'f', '2'):
        lms_table = LMS_GIRLS_WFL
    else:
        raise ValueError(f"Unknown sex: {sex}")

    L, M, S = interpolate_lms(length_cm, lms_table)
    z_score = calculate_z_score(weight_kg, L, M, S)
    percentile = z_to_percentile(z_score)

    return {
        "sex": sex,
        "length_cm": length_cm,
        "weight_kg": weight_kg,
        "L": round(L, 4),
        "M": round(M, 4),
        "S": round(S, 4),
        "z_score": round(z_score, 2),
        "percentile": percentile,
    }


def parse_notes_measurements(notes_data):
    """Parse infant length and weight from clinical notes.

    Prioritizes document_content over other fields to find historical infant data.
    Tries to extract both length and weight from the same text field so they
    come from the same measurement occasion.
    """
    import re

    if not notes_data or not isinstance(notes_data, list) or len(notes_data) == 0:
        return None, None

    # Priority order: document_content first (most likely to contain historical infant data)
    field_order = ["document_content", "intact_physical_examination",
                   "physical_examination", "exam_findings", "exam_conclusion",
                   "chief_complaints", "present_illness"]

    length_patterns = [
        r'recumbent\s+length\s*[:=]?\s*(\d+\.?\d*)\s*cm',
        r'body\s+length\s*[:=]?\s*(\d+\.?\d*)\s*cm',
        r'length\s*[:=\s]\s*(\d+\.?\d*)\s*cm',
        r'身长\s*(\d+\.?\d*)\s*cm',
    ]

    weight_patterns = [
        r'weight\s*[:=\s]\s*(\d+\.?\d*)\s*kg',
        r'body\s+weight\s*[:=]?\s*(\d+\.?\d*)\s*kg',
        r'体重\s*(\d+\.?\d*)\s*kg',
    ]

    for entry in notes_data:
        if not isinstance(entry, dict) or "result" not in entry:
            continue
        rows = entry["result"]
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for field in field_order:
                text = row.get(field, "") or ""
                if not text:
                    continue

                # Try to find both length and weight from the SAME text field
                found_length = None
                found_weight = None

                for pattern in length_patterns:
                    # Find all matches to get the infant one
                    for m in re.finditer(pattern, text, re.IGNORECASE):
                        val = float(m.group(1))
                        if 45.0 <= val <= 103.0:
                            found_length = val
                            break
                    if found_length is not None:
                        break

                for pattern in weight_patterns:
                    for m in re.finditer(pattern, text, re.IGNORECASE):
                        val = float(m.group(1))
                        if 1.0 <= val <= 18.0:  # stricter infant weight range
                            found_weight = val
                            break
                    if found_weight is not None:
                        break

                # Only return if both found in same field (same measurement occasion)
                if found_length is not None and found_weight is not None:
                    return found_length, found_weight

    # Fallback: return whatever we found across all fields
    length_cm = None
    weight_kg = None
    for entry in notes_data:
        if not isinstance(entry, dict) or "result" not in entry:
            continue
        rows = entry["result"]
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for field in field_order:
                text = row.get(field, "") or ""
                if not text:
                    continue
                if length_cm is None:
                    for pattern in length_patterns:
                        m = re.search(pattern, text, re.IGNORECASE)
                        if m:
                            val = float(m.group(1))
                            if 45.0 <= val <= 103.0:
                                length_cm = val
                                break
                if weight_kg is None:
                    for pattern in weight_patterns:
                        for m in re.finditer(pattern, text, re.IGNORECASE):
                            val = float(m.group(1))
                            if 1.0 <= val <= 18.0:
                                weight_kg = val
                                break
                        if weight_kg is not None:
                            break

    return length_cm, weight_kg


async def main(patient_id: str):
    """Main function to query EHR and compute weight-for-length percentile."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date, patient_name
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )

    patient_data = json.loads(patient_result)
    if not patient_data or not patient_data[0].get("result"):
        print(f"No patient found with ID: {patient_id}")
        await manager.cleanup()
        return

    patient_row = patient_data[0]["result"][0]
    sex = patient_row.get("gender", "")
    birth_date = patient_row.get("birth_date", "")
    patient_name = patient_row.get("patient_name", "")

    length_cm = None
    weight_kg = None
    measure_time = None

    # Strategy 1: Query vital signs for infant measurements (length 45-103 cm)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL
              AND weight IS NOT NULL
              AND height != ''
              AND weight != ''
              AND CAST(height AS FLOAT) >= 45.0
              AND CAST(height AS FLOAT) <= 103.0
            ORDER BY measure_time ASC
            LIMIT 1
            """
        },
    )

    vitals_data = json.loads(vitals_result)
    if (vitals_data and isinstance(vitals_data, list) and len(vitals_data) > 0
            and isinstance(vitals_data[0], dict) and vitals_data[0].get("result")
            and isinstance(vitals_data[0]["result"], list) and len(vitals_data[0]["result"]) > 0):
        vitals_row = vitals_data[0]["result"][0]
        if isinstance(vitals_row, dict):
            length_cm = float(str(vitals_row["height"]).replace("cm", "").strip())
            weight_kg = float(str(vitals_row["weight"]).replace("kg", "").strip())
            measure_time = vitals_row.get("measure_time", "")

    # Strategy 2: Search clinical notes for infant length/weight if not found in vital_signs
    if length_cm is None or weight_kg is None:
        try:
            notes_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                    SELECT intact_physical_examination, physical_examination, document_content
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    ORDER BY record_time ASC
                    """
                },
            )
            notes_data = json.loads(notes_result)
            notes_length, notes_weight = parse_notes_measurements(notes_data)
            if length_cm is None and notes_length is not None:
                length_cm = notes_length
            if weight_kg is None and notes_weight is not None:
                weight_kg = notes_weight
        except Exception:
            pass

    if length_cm is None or weight_kg is None:
        print(f"No infant measurements (length 45-103 cm with weight) found for patient: {patient_id}")
        print(f"The CDC Weight-for-Length chart only applies to infants with length 45-103 cm.")
        await manager.cleanup()
        return

    # Compute weight-for-length percentile
    result = compute_weight_for_length_percentile(sex, length_cm, weight_kg)

    # Output results
    print(f"Patient ID: {patient_id}")
    print(f"Patient Name: {patient_name}")
    print(f"Sex: {result['sex']}")
    print(f"Length: {result['length_cm']} cm")
    print(f"Weight: {result['weight_kg']} kg")
    if measure_time:
        print(f"Measurement Time: {measure_time}")
    print(f"LMS Parameters: L={result['L']}, M={result['M']}, S={result['S']}")
    print(f"Weight-for-Length Z-score: {result['z_score']}")
    print(f"Weight-for-Length Percentile: {result['percentile']}")

    # Interpretation
    p = result['percentile']
    if p < 3:
        interp = "Below 3rd percentile - possible wasting/acute malnutrition; nutritional intervention recommended"
    elif p < 5:
        interp = "3rd-5th percentile - borderline low; close nutritional monitoring warranted"
    elif p <= 95:
        interp = "5th-95th percentile - normal weight-for-length proportionality"
    elif p <= 97:
        interp = "95th-97th percentile - high normal; monitor for trends"
    else:
        interp = "Above 97th percentile - possible overweight; dietary counseling may be indicated"
    print(f"Interpretation: {interp}")

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CDC/NCHS Infant Weight for Length Percentiles (< 36 months)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
