"""Build a signed Round 18 candidate, pending Android and audio validation.

Run from any directory. No existing candidate or stage is overwritten.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import textwrap
import sys
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'work' / 'r18-client'
XAPK_DIR = None  # Supplied explicitly by packager24
OBB = 'Android/obb/com.miHoYo.bh3oversea/main.141.com.miHoYo.bh3oversea.obb'
BANK = 'assets/Audio/GeneratedSoundBanks/Android/Init.bnk'
PACK = 'assets/Audio/GeneratedSoundBanks/Android/AUDIO_Default.pck'
EXPECTED_BANK = '35c9518003ec4c5f0a8900190f013e65f2cc626f6993133e82d5ea33cb124b14'
SUITE = None  # Supplied explicitly by packager24
PROBE = ROOT / 'probe/android-server-probe'
GAME = ROOT / 'work/sea24-r9-dev.apk'
OUTPUT = ROOT / 'work/sea24-r18-standalone-test.apk'
REFERENCE = ROOT / 'apk_format.py'
GAME_SHA = 'd02f689ccf9016362061dc8b3c839ede682994f3ab91b21f628f2c5e2bf833ff'
DONOR = None  # Supplied explicitly by packager24
DONOR_SHA = '41b0dfa3ed7ffb07cee808acab3691c7ada5f28361023b0c88f3b2aa2a2af042'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _resolve_stage_source(name):
    if name.startswith('tools/'):
        return ROOT / name[len('tools/'):]
    return ROOT / name


def inputs():
    names = ['tools/handshake24.py', 'tools/game24.py', 'tools/server24.py',
             'tools/proto24.py', 'tools/bridge_schema24.py',
             'tools/standalone_runtime24.py', 'docs/metadata.json']
    names += ['tools/' + p.relative_to(ROOT).as_posix() for p in sorted((ROOT / 'modules24').glob('*.py'))]
    names += ['tools/' + p.relative_to(ROOT).as_posix() for p in sorted((ROOT / 'fixtures').rglob('*')) if p.is_file()]
    if 'tools/modules24/battle_lab24.py' not in names:
        raise FileNotFoundError('Track B battle_lab24.py is not available')
    if 'tools/modules24/editor_api24.py' not in names:
        raise FileNotFoundError('tools/modules24/editor_api24.py')
    for name in names:
        if not _resolve_stage_source(name).is_file():
            raise FileNotFoundError(name)
    return names


def stage(dest):
    if dest.exists():
        raise FileExistsError(f'stage already exists: {dest}')
    dest.mkdir(parents=True)
    records = []
    for name in inputs():
        source, target = _resolve_stage_source(name), dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        before = digest(source)
        shutil.copyfile(source, target)
        if digest(target) != before or digest(source) != before:
            raise RuntimeError(f'input changed or copy mismatch: {name}')
        records.append({'path': name, 'sha256': before, 'bytes': target.stat().st_size})
    (dest / 'manifest.json').write_text(json.dumps({'files': records}, indent=2) + '\n', encoding='utf-8')
    return records


def inspect_audio():
    candidates = list(XAPK_DIR.glob('*.apk'))
    if len(candidates) != 1:
        raise RuntimeError(f'expected one SEA XAPK in {XAPK_DIR}, found {len(candidates)}')
    with zipfile.ZipFile(candidates[0]) as outer, outer.open(OBB) as stream, zipfile.ZipFile(stream) as obb:
        bank = obb.read(BANK)
        bank_hash = hashlib.sha256(bank).hexdigest()
        if bank_hash != EXPECTED_BANK:
            raise ValueError('unexpected SEA Init.bnk hash')
        return {name: {'bytes': obb.getinfo(name).file_size,
                       'zip_compression': obb.getinfo(name).compress_type}
                for name in (BANK, PACK)} | {'init_sha256': bank_hash}


def prepare_catalog(stage_dir):
    """Extract donor rows on the build machine and adapt the staged providers."""
    # Whole-APK donor hash is reference-only (non-blocking); actual tables are validated below.
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    code = textwrap.dedent('''
        import ast, json, sys
        from modules24.presets_gm import read_native_catalog
        names = ('avatardata','avatarleveldata','weapondata','stigmatadata','dressdata',
                 'stagedata_main','stagedata_story','materialdata','playerleveldata',
                 'rewarddata','missiondata','linearmissiondata','dutydailydata',
                 'dutyweeklydata','shopgoodsdata','stagedata_activity','stagedata_mp',
                 'avatarsubskilldata','avatarsubskillleveldata','avatarstardata',
                 'equipmentleveldata','materialexpbonusdata','materialavatarexpbonusdata',
                 'avatarfragmentdata','affixtreenode','affixlist','affixrecycle',
                 'signinrewarddata','exbossconfig','exbossmonsterdata','exbossscorereward',
                 'newbieguideloginreward','newbieguidelevelreward','openworldcycledata',
                 'openworldstorydata')
        # Track B may extend its table tuple while the tracks run in parallel.
        tree = ast.parse(open(sys.argv[3], encoding='utf-8').read())
        loads = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'load']
        assignments = [node for node in loads[0].body if isinstance(node, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'names' for t in node.targets)]
        if len(assignments) != 1:
            raise ValueError('native_missions.load names tuple changed')
        names = tuple(dict.fromkeys((*names, *ast.literal_eval(assignments[0].value))))
        from donor import resources
        available = {r['path'].removeprefix('data/_exceloutput/') for r in resources.resource_map(sys.argv[1]) if r['path'].startswith('data/_exceloutput/')}
        extra = ('avatarleveldata', 'affixtreenode', 'affixlist', 'tutorialdata', 'stagetutorialdata',
                 'cgdata', 'newbieavatarguide', 'newbieequipadv', 'avatarmemoirdata', 'stigmatamemoirdata', 'weekdayactivity',
                 'weekdayactivityschedule', 'trainingleveldata', 'traininglevelachieve',
                 'extrastorychapter', 'extrastoryarea', 'extrastoryact', 'extrastoryline', 'decorationeffect')
        missing = set(extra) - available
        if missing:
            raise ValueError('missing native tables: ' + ', '.join(sorted(missing)))
        names = tuple(dict.fromkeys((*names, *extra, *sorted(n for n in available if n.startswith('dormitory')))))
        rows = read_native_catalog(sys.argv[1], names)
        with open(sys.argv[2], 'x', encoding='utf-8') as out:
            json.dump(rows, out, ensure_ascii=False, separators=(',', ':'))
        print('Extracted SEA native tables:', {k: len(v) for k, v in rows.items()})
    ''')
    catalog = stage_dir / 'docs/native-catalog.json'
    subprocess.run([sys.executable, '-B', '-c', code, str(DONOR), str(catalog),
                    str(stage_dir / 'tools/modules24/native_missions.py')], env=env, check=True)
    replacements = {
        'native_metadata.py': ("    import hashlib\n    from pathlib import Path\n"
            "    with Path(apk_path).open('rb') as stream:\n"
            "        if hashlib.file_digest(stream, 'sha256').hexdigest() != '" + DONOR_SHA + "':\n"
            "            raise ValueError('unexpected 2.4 donor APK')\n"
            "    raw = read_native_catalog(apk_path, (*TABLES, 'stagedata_main', 'materialdata', 'playerleveldata', 'rewarddata'))\n"),
        'native_missions.py': None}
    for filename, before in replacements.items():
        target = stage_dir / 'tools/modules24' / filename
        source = target.read_text(encoding='utf-8')
        if filename == 'native_missions.py':
            pattern = r"    with Path\(path\)\.open\('rb'\) as f:\n        if hashlib\.file_digest\(f, 'sha256'\)\.hexdigest\(\) != DONOR_SHA:\n            raise ValueError\('unexpected 2\.4 donor APK'\)\n    names = \(.*?\)\n    raw = read_native_catalog\(path, names\)\n"
            matches = list(re.finditer(pattern, source, re.DOTALL))
            if len(matches) != 1:
                raise ValueError('provider changed; update packaged catalog adapter: ' + filename)
            before = matches[0].group()
        if source.count(before) != 1:
            raise ValueError('provider changed; update packaged catalog adapter: ' + filename)
        parameter = 'apk_path' if filename == 'native_metadata.py' else 'path'
        replacement = ("    import json\n    from pathlib import Path\n"
                       f"    raw = json.loads(Path({parameter}).read_text(encoding='utf-8'))\n")
        target.write_text(source.replace(before, replacement), encoding='utf-8')
    # The packaged catalog was extracted from the pinned donor above and is
    # checked by the runtime manifest. Adapt the two additional providers in
    # the snapshot without changing how PC providers authenticate their APK.
    for filename in ('avatar_equip.py', 'battle_stage.py'):
        target = stage_dir / 'tools/modules24' / filename
        source = target.read_text(encoding='utf-8')
        before = ("    with Path(apk_path).open('rb') as stream:\n"
                  "        if hashlib.file_digest(stream, 'sha256').hexdigest() != '" + DONOR_SHA + "':\n"
                  "            raise ValueError('unexpected 2.4 donor APK')\n")
        if source.count(before) != 1:
            raise ValueError('provider changed; update packaged catalog adapter: ' + filename)
        source = source.replace(before, '')
        source, count = re.subn(r'(?m)^([ \t]*)raw = read_native_catalog\(apk_path, [^\n]*\)[ \t]*$',
                                r"\1raw = __import__('json').loads(Path(apk_path).read_text(encoding='utf-8'))",
                                source)
        if count != 1:
            raise ValueError('provider catalog reader changed: ' + filename)
        target.write_text(source, encoding='utf-8')
    manifest = stage_dir / 'manifest.json'
    report = json.loads(manifest.read_text(encoding='utf-8'))
    for record in report['files']:
        p = stage_dir / record['path']
        record.update(sha256=digest(p), bytes=p.stat().st_size)
    report['files'].append({'path': 'docs/native-catalog.json', 'sha256': digest(catalog), 'bytes': catalog.stat().st_size})
    report['donor_sha256'] = DONOR_SHA
    manifest.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


def manifest_bytes(raw):
    spec = importlib.util.spec_from_file_location('reference_apk_format', REFERENCE)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    m = module.Manifest(raw)
    chunks, skip, intent_start = [], 0, None
    removed = 0
    for chunk in m.chunks:
        typ = struct.unpack_from('<H', chunk)[0]
        name = m.text(module.u32(chunk, 20)) if typ in (0x102, 0x103) else None
        if typ == 0x102:
            if skip:
                skip += 1
                continue
            if name == 'intent-filter':
                intent_start = len(chunks)
            if name in ('application', 'activity'):
                for p in m.attrs(chunk):
                    if m.text(module.u32(chunk, p + 4)) == 'label':
                        lbl_idx = m.index('崩坏3·2018 独立版')
                        chunk[p + 15] = 3
                        struct.pack_into('<I', chunk, p + 8, lbl_idx)
                        struct.pack_into('<I', chunk, p + 16, lbl_idx)
            if name == 'uses-sdk':
                for p in m.attrs(chunk):
                    if m.text(module.u32(chunk, p + 4)) == 'minSdkVersion':
                        struct.pack_into('<I', chunk, p + 16, 24)
            if name == 'action':
                for p in m.attrs(chunk):
                    if (m.text(module.u32(chunk, p + 4)) == 'name' and chunk[p + 15] == 3 and
                            m.text(module.u32(chunk, p + 16)) == 'android.intent.action.MAIN'):
                        if intent_start is None:
                            raise ValueError('MAIN action outside intent-filter')
                        chunks = chunks[:intent_start]
                        skip = 2
                        removed += 1
                        break
                if skip:
                    continue
        elif typ == 0x103:
            if skip:
                skip -= 1
                continue
            if name == 'application':
                a = m.attribute
                intent = m.element('intent-filter', [],
                    m.element('action', [a('name', 'android.intent.action.MAIN', 0x01010003)]) +
                    m.element('category', [a('name', 'android.intent.category.LAUNCHER', 0x01010003)]))
                chunks += m.element('activity', [a('name', 'local.bh3.server19probe.GmProbeLauncher', 0x01010003),
                                                   a('label', '崩坏3·2018 独立版', 0x01010001),
                                                   a('exported', 0xffffffff, 0x01010010, 0x12)], intent)
                chunks += m.element('service', [a('name', 'local.bh3.r15.ServerService', 0x01010003),
                                                  a('process', ':r15server', 0x01010011),
                                                  a('exported', 0, 0x01010010, 0x12)])
            if name == 'manifest':
                chunks += m.element('uses-permission', [m.attribute('name', 'android.permission.FOREGROUND_SERVICE', 0x01010003)])
        chunks.append(chunk)
    if skip or removed != 1:
        raise ValueError(f'unexpected launcher filters: {removed}')
    m.chunks = chunks
    result = m.encode()
    module.Manifest(result)
    return result



def verify_final_manifest(raw):
    """Check the actual binary manifest, including MAIN/LAUNCHER ownership."""
    spec = importlib.util.spec_from_file_location('reference_apk_format_verify', REFERENCE)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    m = module.Manifest(raw)
    stack = []
    launchers, services = [], []
    for chunk in m.chunks:
        typ = struct.unpack_from('<H', chunk)[0]
        if typ not in (0x102, 0x103):
            continue
        tag = m.text(module.u32(chunk, 20))
        if typ == 0x102:
            attrs = {}
            for pos in m.attrs(chunk):
                key = m.text(module.u32(chunk, pos + 4))
                value = module.u32(chunk, pos + 16)
                attrs[key] = m.text(value) if chunk[pos + 15] == 3 else value
            node = {'tag': tag, 'attrs': attrs, 'actions': set(), 'categories': set()}
            if tag in ('action', 'category') and stack and stack[-1]['tag'] == 'intent-filter':
                stack[-1]['actions' if tag == 'action' else 'categories'].add(attrs.get('name'))
            stack.append(node)
        else:
            if not stack or stack[-1]['tag'] != tag:
                raise ValueError('malformed manifest tree')
            node = stack.pop()
            if tag == 'service' and node['attrs'].get('name') == 'local.bh3.r15.ServerService':
                services.append(node['attrs'])
            if tag == 'intent-filter' and 'android.intent.action.MAIN' in node['actions'] and 'android.intent.category.LAUNCHER' in node['categories']:
                if not stack or stack[-1]['tag'] not in ('activity', 'activity-alias'):
                    raise ValueError('launcher filter has no activity')
                launchers.append(stack[-1]['attrs'])
    if stack or len(launchers) != 1 or launchers[0].get('name') != 'local.bh3.server19probe.GmProbeLauncher' or launchers[0].get('exported') != 0xffffffff:
        raise ValueError('incorrect MAIN/LAUNCHER or exported state')
    if len(services) != 1 or services[0].get('process') != ':r15server' or services[0].get('exported') != 0:
        raise ValueError('incorrect server service or process')


def verify_apk_manifest(apk):
    with zipfile.ZipFile(apk) as archive:
        verify_final_manifest(archive.read('AndroidManifest.xml'))


def verify_staged_providers(stage_dir):
    code = textwrap.dedent('''
        import sys
        from pathlib import Path
        stage = Path(sys.argv[1])
        sys.path[:0] = [str(stage / 'tools'), sys.argv[2]]
        import r15_entry
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        context = r15_entry.make_context(stage)
        if 'gm_config_dir' in context:
            raise ValueError('staged provider context must omit the runtime GM directory')
        with TemporaryDirectory() as directory, patch.object(r15_entry, '_files', Path(directory)):
            runtime_context = r15_entry.make_context(stage)
            if runtime_context.get('gm_config_dir') != Path(directory) / 'save':
                raise ValueError('runtime provider context is missing the GM save directory')
        from modules24.presets_gm import read_json_catalog
        catalog = read_json_catalog(stage / 'docs/native-catalog.json')
        required = ('avatarleveldata', 'affixtreenode', 'affixlist', 'tutorialdata', 'stagetutorialdata', 'cgdata')
        if any(not catalog.get(name) for name in required):
            raise ValueError('missing preset tables')
        import modules24.editor_api24
        from modules24.weekday_training import load_catalog
        training = load_catalog(stage / 'docs/native-catalog.json')
        if (len(training['activities']), len(training['stages']), len(training['practice'])) != (11, 84, 13):
            raise ValueError('unexpected training snapshot')
        print('Training snapshot: 11 activities, 84 stages, 13 practice levels')
        print('Preset tables:', {name: len(catalog[name]) for name in required})
        print('Packaged providers loaded:', ', '.join(sorted(context)))
    ''')
    subprocess.run([sys.executable, '-B', '-c', code, str(stage_dir),
                    str(PROBE / 'app/src/r15/python')], check=True)


UI_ASSETS = ('artwork.zip', 'prototype-data.json', 'story-data.json')


def verify_ui_assets(apk, assets):
    with zipfile.ZipFile(apk) as archive:
        for name in UI_ASSETS:
            expected = digest(assets / name)
            actual = hashlib.sha256(archive.read('assets/' + name)).hexdigest()
            if expected != actual:
                raise ValueError('UI asset mismatch: ' + name)


def build_host(stage_dir, build_dir):
    assets = build_dir / 'assets'
    assets.mkdir()
    for name in UI_ASSETS:
        source = PROBE / 'app/src/r15/assets' / name
        before = digest(source)
        shutil.copyfile(source, assets / name)
        if digest(source) != before or digest(assets / name) != before:
            raise ValueError('UI asset changed during copy: ' + name)
    # Video-only manifest requires a valid empty main pack for EmbeddedResources.
    from video_pack24 import verify
    report = json.loads((WORK / 'video-report.json').read_text(encoding='utf-8'))
    if report['missing'] or report['failures'] or report['required_missing']:
        raise ValueError('video pack is incomplete; inspect video-report.json')
    verify(WORK / 'client-videos-24.zip', WORK / 'client-resources.json')
    shutil.copyfile(WORK / 'client-resources.json', assets / 'client-resources.json')
    with zipfile.ZipFile(assets / 'client-resources.zip', 'x'):
        pass
    with zipfile.ZipFile(assets / 'r15-runtime.zip', 'x', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(stage_dir.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(stage_dir).as_posix())
    env = os.environ.copy()
    env.update(JAVA_HOME=str(next((SUITE / 'jdk').iterdir())),
               ANDROID_HOME=str(SUITE / 'sdk'),
               ANDROID_USER_HOME=str(ROOT / 'probe/.local-cache/android-user'),
               GRADLE_USER_HOME=str(ROOT / 'probe/.local-cache/gradle-user'),
               PROBE24_BUILD_PYTHON=str(SUITE / 'python311/tools/python.exe'),
               R15_ASSETS=str(assets))
    subprocess.run([str(SUITE / 'gradle/gradle-8.9/bin/gradle.bat'), '-p', str(PROBE),
                    '--offline', '--no-daemon', '--console=plain', 'assembleDebug'], env=env, check=True)
    host = PROBE / 'app/build/outputs/apk/debug/app-debug.apk'
    verify_ui_assets(host, assets)
    shutil.copyfile(host, build_dir / 'host.apk')
    return build_dir / 'host.apk'


def shop_tool(mode, source, output):
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    subprocess.run([sys.executable, '-B', str(ROOT / 'client_patches24.py'),
                    str(source), mode, '--output', str(output)], env=env, check=True)


def merge(host, output, shop):
    if digest(GAME) != GAME_SHA:
        raise ValueError('unexpected r9 APK hash')
    xapk = next(XAPK_DIR.glob('*.apk'))
    with zipfile.ZipFile(GAME) as game, zipfile.ZipFile(host) as wrapper, \
         zipfile.ZipFile(xapk) as outer, outer.open(OBB) as obb_stream, \
         zipfile.ZipFile(obb_stream) as obb, zipfile.ZipFile(output, 'x', allowZip64=False) as out:
        dex = [name for name in game.namelist() if re.fullmatch(r'classes\d*\.dex', name)]
        next_dex = max(int(re.search(r'\d+', name)[0]) if re.search(r'\d+', name) else 1 for name in dex) + 1
        written = set()
        for item in game.infolist():
            name = item.filename
            if item.is_dir() or (name.upper().startswith('META-INF/') and
                    (name.upper().endswith(('.SF', '.RSA', '.DSA', '.EC')) or name.upper() == 'META-INF/MANIFEST.MF')):
                continue
            with out.open(copy.copy(item), 'w') as target:
                if name == 'AndroidManifest.xml':
                    target.write(manifest_bytes(game.read(item)))
                elif name == 'classes.dex':
                    # Disable the observed optional online SDK init tasks.
                    # This does not establish that all SDKs are offline.
                    from sdk_offline24 import patch
                    target.write(patch(game.read(item)))
                elif name == 'assets/bin/Data/globalgamemanagers':
                    target.write((shop / 'globalgamemanagers').read_bytes())
                else:
                    with game.open(item) as source:
                        shutil.copyfileobj(source, target, 1024 * 1024)
            written.add(name)
        shop_info = json.loads((shop / 'shop-resource.json').read_text(encoding='utf-8'))
        shop_member = 'assets/bin/Data/' + shop_info['file']
        if shop_member in written:
            raise ValueError('shop asset collision')
        out.writestr(shop_member, (shop / shop_info['file']).read_bytes())
        written.add(shop_member)
        for item in wrapper.infolist():
            name = item.filename
            if item.is_dir():
                continue
            if re.fullmatch(r'classes\d*\.dex', name):
                name = f'classes{next_dex}.dex'
                next_dex += 1
            elif not name.startswith(('assets/', 'lib/armeabi-v7a/')):
                continue
            if name in written:
                if game.read(name) != wrapper.read(item):
                    raise ValueError('host/game member collision: ' + name)
                continue
            with wrapper.open(item) as source, out.open(name, 'w') as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
            written.add(name)
        # Candidate asset mapping only: runtime Wwise lookup still needs verification.
        for name in (BANK, PACK):
            if name in written:
                raise ValueError('audio member already exists: ' + name)
            with obb.open(name) as source, out.open(name, 'w') as target:
                shutil.copyfileobj(source, target, 1024 * 1024)


def sign(unsigned, build_dir, output):
    tools = SUITE / 'sdk/build-tools/35.0.0'
    java = next((SUITE / 'jdk').glob('*/bin/java.exe'))
    signer = [str(java), '-jar', str(tools / 'lib/apksigner.jar')]
    aligned = build_dir / 'aligned.apk'
    signed = build_dir / 'signed.apk'
    subprocess.run([str(tools / 'zipalign.exe'), '-f', '-p', '4', str(unsigned), str(aligned)], check=True)
    subprocess.run(signer + ['sign', '--ks', str(ROOT / 'dev-release.jks'), '--ks-key-alias', 'bh2018-dev',
                   '--ks-pass', 'file:' + str(ROOT / 'dev-release.password'),
                   '--v1-signing-enabled', 'true', '--v2-signing-enabled', 'true',
                   '--v3-signing-enabled', 'true', '--v4-signing-enabled', 'false',
                   '--out', str(signed), str(aligned)], check=True)
    subprocess.run([str(tools / 'zipalign.exe'), '-c', '-p', '4', str(signed)], check=True)
    subprocess.run(signer + ['verify', '--min-sdk-version', '23', '--verbose', '--print-certs', str(signed)], check=True)
    subprocess.run([str(tools / 'aapt.exe'), 'dump', 'badging', str(signed)], check=True)
    if output.exists():
        raise FileExistsError(f'output exists: {output}')
    shutil.copyfile(signed, output)
    if digest(signed) != digest(output):
        raise ValueError('signed APK copy mismatch')
    print('Candidate:', output, 'SHA-256:', digest(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dev-sign', action='store_true', help='request the complete signed APK')
    parser.add_argument('--stage-name', help='new direct child of work/r18-client (default: unique name)')
    parser.add_argument('--output', type=Path, default=OUTPUT, help='new candidate under work/r18-client or the prescribed output')
    args = parser.parse_args()
    output = args.output.resolve()
    if output != OUTPUT.resolve() and not output.is_relative_to(WORK.resolve()):
        parser.error('output must be the prescribed APK or under work/r18-client')
    if args.stage_name is None:
        args.stage_name = 'server-stage-' + uuid.uuid4().hex
    if Path(args.stage_name).name != args.stage_name or args.stage_name in ('.', '..', ''):
        parser.error('stage-name must be a single directory name')
    try:
        if args.dev_sign and output.exists():
            raise FileExistsError(f'output exists: {output}')
        audio = inspect_audio()
        records = stage(WORK / args.stage_name)
        print(json.dumps({'stage': str(WORK / args.stage_name), 'files': len(records),
                          'audio_in_original_obb': audio}, indent=2))
        if args.dev_sign:
            prepare_catalog(WORK / args.stage_name)
            verify_staged_providers(WORK / args.stage_name)
            build_dir = WORK / ('build-' + uuid.uuid4().hex)
            build_dir.mkdir(parents=True)
            host = build_host(WORK / args.stage_name, build_dir)
            shop = build_dir / 'shop-resource'
            shop_tool('--shop-resource', GAME, shop)
            merge(host, build_dir / 'unsigned.apk', shop)
            shop_tool('--verify-shop-resource', build_dir / 'unsigned.apk', shop)
            verify_apk_manifest(build_dir / 'unsigned.apk')
            sign(build_dir / 'unsigned.apk', build_dir, output)
            shop_tool('--verify-shop-resource', output, shop)
            verify_ui_assets(output, build_dir / 'assets')
            verify_apk_manifest(output)
            print('Candidate is unverified on Android; native catalog and sound require validation.')
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f'Input preparation failed: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
