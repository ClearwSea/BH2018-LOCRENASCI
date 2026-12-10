"""Start the packaged service in the app's private files directory."""
import hashlib
import io
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
import sys
import tempfile
from threading import RLock
from urllib.parse import unquote
import zipfile

_runtime = None
_stage = None
_files = None
_prepare_lock = RLock()


def prepare(context):
    global _stage, _files
    logging.basicConfig(level=logging.INFO, format='%(levelname)s:%(message)s')
    files = Path(str(context.getFilesDir().getAbsolutePath()))
    with _prepare_lock:
        # An APK update restarts its processes. Reuse the verified asset for this process.
        if _files == files and _stage is not None:
            return _stage
        stage = _publish_runtime(files, _read_asset(context))
        sys.path.insert(0, str(stage / 'tools'))
        _stage, _files = stage, files
        return stage


def _read_asset(context):
    from java import jarray, jbyte
    stream = context.getAssets().open('r15-runtime.zip')
    buffer = jarray(jbyte)(65536)
    data = io.BytesIO()
    try:
        while True:
            size = stream.read(buffer)
            if size < 0:
                break
            data.write(bytes(buffer)[:size])
    finally:
        stream.close()
    return data.getvalue()


def _publish_runtime(files, raw):
    digest = hashlib.sha256(raw).hexdigest()
    # The verified directory has a distinct name from the former in-place extraction.
    stage = files / ('runtime-verified-' + digest)
    if stage.is_dir():
        return stage
    with tempfile.TemporaryDirectory(prefix='.runtime-', dir=files) as temp:
        output = Path(temp).resolve() / 'stage'
        output.mkdir()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            records = json.loads(archive.read('manifest.json'))['files']
            for record in records:
                name = record['path']
                target = (output / name).resolve()
                if not target.is_relative_to(output):
                    raise ValueError('invalid runtime member')
                payload = archive.read(name)
                if hashlib.sha256(payload).hexdigest() != record['sha256']:
                    raise ValueError('runtime member checksum mismatch: ' + name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
        try:
            output.rename(stage)
        except OSError:
            # The launcher and service can prepare the same ZIP concurrently.
            if not stage.is_dir():
                raise
    return stage


@lru_cache(maxsize=2)
def native_catalog(stage):
    from modules24.presets_gm import read_json_catalog
    return read_json_catalog(stage / 'docs/native-catalog.json')


def start(context):
    global _runtime
    stage = prepare(context)
    files = _files
    import gm_entry24
    gm_entry24.configure(context)
    from standalone_runtime24 import Runtime
    _runtime = Runtime(stage, files / 'save' / 'account.json', 'local',
                       module_context=make_context, cached_sdk_identity=cached_sdk_identity(context))
    addresses = _runtime.start()
    print('R15 listening: ' + str(addresses), flush=True)


def cached_sdk_identity(context):
    # SEA's token-login path keeps the existing Unity account token. Recover
    # that local credential from app-private preferences at service startup.
    prefs = context.getSharedPreferences(str(context.getPackageName()) + '.v2.playerprefs', 0)
    try:
        raw = prefs.getString('GENERAL_DATA', '')
        account = json.loads(unquote(str(raw)))['_account'] if raw else None
        if not isinstance(account, dict) or account.get('name') != 'local':
            return None
        uid = account.get('uid')
        token = account.get('token')
        if not isinstance(uid, str) or not re.fullmatch(r'[1-9][0-9]{0,9}', uid):
            return None
        if isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
            return int(uid), token
    except (ValueError, KeyError, TypeError):
        return None
    return None


def make_context(stage):
    from modules24.battle_lab24 import runtime_context as training_context
    from modules24.native_metadata import verify_stage_signature, stage_sync
    from modules24.battle_stage import load_compat_stage_provider
    from modules24.avatar_equip import load_growth_catalog
    from modules24.native_missions import load as load_missions
    from modules24.economy_gacha import mission_data
    from modules24.weekday_training import load_catalog as load_weekday_catalog
    catalog = stage / 'docs/native-catalog.json'
    context = training_context(stage, _files)
    if _files is not None:
        context['gm_config_dir'] = _files / 'save'
    images = stage / 'peripheral-images'
    context['bulletin_image_paths'] = {
        name: (images / f'{name}.png').relative_to(stage).as_posix()
        for name in ('announcement', 'update', 'bridge1', 'bridge2')
        if (images / f'{name}.png').is_file()
    }
    context['gacha_supply_images'] = {
        path.stem: path.relative_to(stage).as_posix()
        for path in (images / 'supply').glob('*.png')
    }
    import gm_entry24
    context['gm_command_handler'] = gm_entry24.handle
    (context['metadata'], context['stage_config'], context['stage_available'],
     context['stage_plan'], context['stage_settle'], context['stage_preflight']) = load_compat_stage_provider(catalog)
    context['growth_catalog'] = load_growth_catalog(catalog)
    context['stage_verify_signature'] = verify_stage_signature
    context.update(load_missions(catalog))
    from modules24.presets_gm import native_guide_ids, client_compat_guide_ids, _available
    guides = native_catalog(stage)
    compat = set(client_compat_guide_ids(guides))
    context['native_guides'] = {identity: None for identity in native_guide_ids(guides)}
    for row in guides['tutorialdata']:
        if _available(row) or int(row['id']) in compat:
            context['native_guides'][int(row['id'])] = (int(row['Reward']), bool(int(row['SkipReward'])))
    context['weekday_catalog'] = load_weekday_catalog(catalog)
    from modules24.chronology24 import load_catalog as load_chronology_catalog
    context['chronology_catalog'] = load_chronology_catalog(catalog)
    def combined_sync(state):
        return stage_sync(state) + mission_data(state, b'', context)
    context['stage_sync'] = combined_sync
    return context


def stop():
    global _runtime
    if _runtime is not None:
        _runtime.stop()
        _runtime = None


def switch_save(mode):
    # The service serializes commands. stop waits for all request writers.
    stop()
    if _stage is None or _files is None:
        raise RuntimeError('runtime has not been initialized')
    from modules24.presets_gm import apply_standard_preset
    from server24 import AccountState
    path = _files / 'save' / 'account.json'
    catalog = native_catalog(_stage)
    from modules24.native_missions import load as load_missions
    mission_context = load_missions(_stage / 'docs/native-catalog.json') if mode == 'full_level' else None
    apply_standard_preset(AccountState(path), catalog, mode, mission_context)



def import_save():
    stop()
    from server24 import AccountState, INITIAL_STATE, normalize_account
    from modules24.presets_gm import _backup_save
    path = _files / 'save' / 'account.json'
    source = _files / 'save-import.json'
    raw = source.read_bytes()
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('存档超过 16 MiB')
    state = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(state, dict) or state.get('schema') != 1 or any(
            type(state.get(k)) is not type(v) for k, v in INITIAL_STATE.items() if k != 'uid'):
        raise ValueError('存档格式不匹配')
    normalize_account(state)
    AccountState._validate(state)
    account = AccountState(path)
    _backup_save(path)
    account._save(state)
    source.unlink()


def export_save():
    stop()
    from server24 import AccountState
    path = _files / 'save' / 'account.json'
    AccountState(path)
    return path.read_text(encoding='utf-8')


def edit_save():
    stop()
    from server24 import AccountState
    from modules24.presets_gm import _backup_save
    import editor_entry24
    path = _files / 'save' / 'account.json'
    operation = json.loads((_files / 'editor-operation.json').read_text(encoding='utf-8'))
    editor_entry24.CATALOG = native_catalog(_stage)
    account = AccountState(path)
    result = editor_entry24.apply(json.dumps(editor_entry24._view(account.data)), json.dumps(operation))
    updated = editor_entry24._validated(result)
    _backup_save(path)
    account._save(updated)
    account.data = updated
