"""Manual smoke test for per-pair skill isolation in ToolBroker.

Run with:
  cd main/src/ms-swift/plugins/medcalc_sage
  PYTHONPATH=$PWD:/mnt/.../medcalc/mcp_server_agent \
    /root/anaconda3/envs/ms-swift/bin/python _test_pair_isolation.py
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

# Make the plugin importable (mirrors how plugin.py is loaded by swift).
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent.parent.parent / 'medcalc' / 'mcp_server_agent'))

import medcalc_sage_config  # noqa: E402
import medcalc_sage_skills  # noqa: E402
import medcalc_sage_tools  # noqa: E402


def banner(s: str) -> None:
    print('\n' + '=' * 8 + ' ' + s + ' ' + '=' * 8)


def assert_eq(actual, expected, label):
    if actual == expected:
        print(f'  OK {label}')
    else:
        print(f'  FAIL {label}: actual={actual!r} expected={expected!r}')
        raise SystemExit(1)


def assert_true(cond, label):
    if cond:
        print(f'  OK {label}')
    else:
        print(f'  FAIL {label}')
        raise SystemExit(1)


async def main() -> None:
    cfg = medcalc_sage_config.get_config()
    skills_root = Path(cfg.skills_root_path)
    print(f'SKILLS_ROOT={skills_root}')

    # Clean state. Only wipe entries that look like ours; preserve .gitkeep.
    if skills_root.exists():
        for child in skills_root.iterdir():
            if child.name == '.gitkeep':
                continue
            if child.is_symlink() or child.is_file():
                child.unlink(missing_ok=True)
            else:
                shutil.rmtree(child, ignore_errors=True)
    skills_root.mkdir(parents=True, exist_ok=True)

    broker = medcalc_sage_tools.ToolBroker()
    pairA = medcalc_sage_skills.PairState(pair_id=uuid.uuid4().hex, scenario='test_A')
    pairB = medcalc_sage_skills.PairState(pair_id=uuid.uuid4().hex, scenario='test_B')
    print(f'pairA.id={pairA.pair_id}\npairB.id={pairB.pair_id}')

    SKILL_MD_A = (
        '---\n'
        'name: bmi_calculator\n'
        'description: AAA description for BMI\n'
        '---\n'
        'AAA body\n')
    SKILL_MD_B = (
        '---\n'
        'name: bmi_calculator\n'
        'description: BBB description for BMI\n'
        '---\n'
        'BBB body\n')
    MAIN_PY_A = 'def bmi_calculator(weight_kg, height_m):\n    return weight_kg / (height_m**2)  # AAA\n'
    MAIN_PY_B = 'def bmi_calculator(w, h):\n    return w / (h*h)  # BBB\n'

    banner('1. same-name create_file: pairA writes AAA, pairB writes BBB')
    obs = await broker.call(pairA, 0, 'file_manager', 'create_file',
                             {'file_path': 'bmi_calculator/SKILL.md', 'content': SKILL_MD_A})
    print('  pairA create SKILL.md ->', obs)
    obs = await broker.call(pairA, 0, 'file_manager', 'create_file',
                             {'file_path': 'bmi_calculator/scripts/main.py', 'content': MAIN_PY_A})
    print('  pairA create main.py  ->', obs)
    obs = await broker.call(pairB, 0, 'file_manager', 'create_file',
                             {'file_path': 'bmi_calculator/SKILL.md', 'content': SKILL_MD_B})
    print('  pairB create SKILL.md ->', obs)
    obs = await broker.call(pairB, 0, 'file_manager', 'create_file',
                             {'file_path': 'bmi_calculator/scripts/main.py', 'content': MAIN_PY_B})
    print('  pairB create main.py  ->', obs)

    assert_eq(pairA.created_skills, ['bmi_calculator'], 'pairA.created_skills is short name')
    assert_eq(pairB.created_skills, ['bmi_calculator'], 'pairB.created_skills is short name')

    a_disk = skills_root / f'{pairA.pair_id}__bmi_calculator' / 'SKILL.md'
    b_disk = skills_root / f'{pairB.pair_id}__bmi_calculator' / 'SKILL.md'
    assert_true(a_disk.exists(), 'pairA SKILL.md exists at prefixed path')
    assert_true(b_disk.exists(), 'pairB SKILL.md exists at prefixed path')
    assert_eq(a_disk.read_text(), SKILL_MD_A, 'pairA SKILL.md content == AAA')
    assert_eq(b_disk.read_text(), SKILL_MD_B, 'pairB SKILL.md content == BBB')

    banner('2. read_file isolation')
    obs_a = await broker.call(pairA, 1, 'file_manager', 'read_file',
                                  {'file_path': 'bmi_calculator/SKILL.md'})
    obs_b = await broker.call(pairB, 1, 'file_manager', 'read_file',
                                  {'file_path': 'bmi_calculator/SKILL.md'})
    print('  pairA read first line:', obs_a.splitlines()[0] if obs_a else '(empty)')
    print('  pairB read first line:', obs_b.splitlines()[0] if obs_b else '(empty)')
    assert_true('AAA body' in obs_a, 'pairA reads AAA content')
    assert_true('BBB body' in obs_b, 'pairB reads BBB content')
    assert_true('AAA body' not in obs_b, 'pairB does NOT see AAA')
    assert_true('BBB body' not in obs_a, 'pairA does NOT see BBB')
    assert_true(pairA.pair_id not in obs_a, 'pairA response does not leak pair_id prefix')
    assert_true(pairB.pair_id not in obs_b, 'pairB response does not leak pair_id prefix')

    banner('3. skill_search isolation + prefix stripping')
    # Use the exact name; server uses 2-gram Jaccard with min_similarity=0.5
    # so partial queries like 'bmi' fall below threshold.
    s_a = await broker.call(pairA, 1, 'skill_search', 'skill_search',
                                {'query': 'bmi_calculator', 'top_n': 5})
    s_b = await broker.call(pairB, 1, 'skill_search', 'skill_search',
                                {'query': 'bmi_calculator', 'top_n': 5})
    obj_a = json.loads(s_a)
    obj_b = json.loads(s_b)
    print('  pairA results:', json.dumps(obj_a['results'], ensure_ascii=False))
    print('  pairB results:', json.dumps(obj_b['results'], ensure_ascii=False))
    assert_eq(len(obj_a['results']), 1, 'pairA sees exactly 1 skill')
    assert_eq(len(obj_b['results']), 1, 'pairB sees exactly 1 skill')
    assert_eq(obj_a['results'][0]['directory_name'], 'bmi_calculator',
              'pairA directory_name is short')
    assert_eq(obj_b['results'][0]['directory_name'], 'bmi_calculator',
              'pairB directory_name is short')
    assert_true(pairA.pair_id not in s_a, 'pairA skill_search response no pair_id leak')
    assert_true(pairB.pair_id not in s_b, 'pairB skill_search response no pair_id leak')
    assert_eq(obj_a['results'][0]['description'], 'AAA description for BMI',
              'pairA description is from AAA frontmatter')
    assert_eq(obj_b['results'][0]['description'], 'BBB description for BMI',
              'pairB description is from BBB frontmatter')

    banner('4. bash isolation via .pair_views/ symlinks')
    ls_a = await broker.call(pairA, 1, 'bash', 'bash', {'command': 'ls'})
    ls_b = await broker.call(pairB, 1, 'bash', 'bash', {'command': 'ls'})
    print('  pairA ls:', ls_a)
    print('  pairB ls:', ls_b)
    assert_true('bmi_calculator' in ls_a, 'pairA ls shows bmi_calculator (via symlink)')
    assert_true('bmi_calculator' in ls_b, 'pairB ls shows bmi_calculator (via symlink)')
    assert_true(pairA.pair_id not in ls_a, 'pairA ls does not show its prefix')
    assert_true(pairB.pair_id not in ls_b, 'pairB ls does not show its prefix')
    assert_true(pairB.pair_id not in ls_a, 'pairA ls does NOT show pairB prefix')

    cat_a = await broker.call(pairA, 1, 'bash', 'bash',
                                  {'command': 'cat bmi_calculator/SKILL.md'})
    cat_b = await broker.call(pairB, 1, 'bash', 'bash',
                                  {'command': 'cat bmi_calculator/SKILL.md'})
    assert_true('AAA body' in cat_a, 'pairA cat -> AAA')
    assert_true('BBB body' in cat_b, 'pairB cat -> BBB')

    banner('5. release_pair drops view dir but keeps real skill dir')
    view_a = skills_root / '.pair_views' / pairA.pair_id
    real_a = skills_root / f'{pairA.pair_id}__bmi_calculator'
    assert_true(view_a.exists(), 'view dir exists before release')
    await broker.release_pair(pairA.pair_id)
    assert_true(not view_a.exists(), 'view dir gone after release')
    assert_true(real_a.exists(), 'real skill dir kept after release')

    banner('6. count_skill_uses semantic preserved')
    code_phase1 = (
        'from skills import bmi_calculator\n'
        'print(bmi_calculator(weight_kg=70, height_m=1.75))\n')
    n = medcalc_sage_skills.count_skill_uses(code_phase1, pairB.created_skills)
    assert_eq(n, 1, 'count_skill_uses finds short-name reuse')
    code_redef = 'def bmi_calculator(w, h): return w / (h*h)\nbmi_calculator(70, 1.75)\n'
    n2 = medcalc_sage_skills.count_skill_uses(code_redef, pairB.created_skills)
    assert_eq(n2, 0, 'count_skill_uses skips re-implementation (def in code)')

    print('\nALL CHECKS PASSED')


if __name__ == '__main__':
    asyncio.run(main())
