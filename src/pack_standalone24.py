"""Stage the current 2.4 server inputs for ARMv7 integration; APK build is OPEN."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
OUT = (ROOT / 'work/r14-client').resolve()
FILES = ('tools/handshake24.py', 'tools/game24.py', 'tools/server24.py',
         'tools/proto24.py', 'tools/bridge_schema24.py',
         'tools/standalone_runtime24.py',
         'tools/modules24/__init__.py', 'tools/modules24/router.py',
         'tools/modules24/avatar_equip.py', 'tools/modules24/battle_stage.py',
         'tools/modules24/economy_gacha.py', 'tools/modules24/modes_social.py',
         'tools/modules24/fallback24.py', 'tools/modules24/presets_gm.py',
         'tools/modules24/native_metadata.py',
         'tools/modules24/native_missions.py',
         'tools/fixtures/bridge24.json', 'tools/fixtures/DataVersion.unity3d',
         'tools/fixtures/data/baked24.unity3d',
         'docs/metadata.json')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage', required=True, type=Path, help='new directory under work/r14-client')
    p.add_argument('--dev-sign', action='store_true', help='reserved for integration; currently unavailable')
    args = p.parse_args()
    if args.dev_sign:
        p.error('OPEN: integrated APK assembly and dev signing are not implemented')
    dest = args.stage.resolve()
    if not dest.is_relative_to(OUT) or dest == OUT or dest.exists():
        p.error('stage must be a new directory under work/r14-client')
    missing = [name for name in FILES if not (ROOT / name).is_file()]
    if missing:
        p.error('missing inputs: ' + ', '.join(missing))
    dest.mkdir(parents=True)
    records = []
    for name in FILES:
        source, target = ROOT / name, dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        a = hashlib.sha256(source.read_bytes()).hexdigest()
        b = hashlib.sha256(target.read_bytes()).hexdigest()
        if a != b:
            raise ValueError('readback mismatch: ' + name)
        records.append({'path': name, 'sha256': b, 'bytes': target.stat().st_size})
    report = {'status': 'staged_only', 'abi': 'armeabi-v7a', 'files': records,
              'open': ['Android service and runtime adaptation', 'real providers and full A/B/C functionality',
                       'APK merge and dev signing', 'on-device validation']}
    (dest / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
