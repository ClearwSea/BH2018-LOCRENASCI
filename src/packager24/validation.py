"""Read-only validation for BH2018 build inputs and resource artifacts."""
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

APK = 'com.miHoYo.bh3oversea.apk'
OBB = 'Android/obb/com.miHoYo.bh3oversea/main.141.com.miHoYo.bh3oversea.obb'
UI_ASSETS = ('launcher-hero-bg.png', 'artwork.zip', 'prototype-data.json', 'story-data.json')
VIDEO = 'external/assets/Video/'
OBB_PACK = 'obb/main.141.com.miHoYo.bh3oversea.obb'


def _names(z):
    names = z.namelist()
    if len(names) != len(set(names)):
        raise ValueError('duplicate ZIP members')
    return set(names)


def identify_sea(path):
    with ZipFile(path) as outer:
        names = _names(outer)
        if APK not in names or OBB not in names:
            raise ValueError('SEA container must include original APK and OBB')
        with outer.open(APK) as nested, ZipFile(nested) as apk:
            if 'AndroidManifest.xml' not in _names(apk):
                raise ValueError('SEA APK missing AndroidManifest.xml')
        with outer.open(OBB) as nested, ZipFile(nested) as obb:
            _names(obb)
    return {'kind': 'sea-xapk', 'apk': APK, 'obb': OBB}


def identify_donor(path):
    with ZipFile(path) as apk:
        names = _names(apk)
        required = {'AndroidManifest.xml', 'assets/bin/Data/globalgamemanagers'}
        if not required <= names:
            raise ValueError('donor APK missing required entries')
    return {'kind': 'donor-apk'}


def hash_file(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def ui_hashes(directory):
    return {name: hash_file(Path(directory) / name) for name in UI_ASSETS}


def verify_ui(apk_path, hashes):
    if set(hashes) != set(UI_ASSETS):
        raise ValueError('incomplete UI asset hashes')
    with ZipFile(apk_path) as apk:
        names = _names(apk)
        for name in UI_ASSETS:
            member = 'assets/' + name
            if member not in names:
                raise ValueError('missing UI asset: ' + member)
            with apk.open(member) as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != hashes[name]:
                    raise ValueError('UI asset hash mismatch: ' + member)


def verify_video(archive, manifest):
    data = json.loads(Path(manifest).read_text(encoding='utf-8'))
    entries = [e for e in data['entries'] if e.get('pack') == 'video']
    paths = [e['path'] for e in entries]
    if len(paths) != len(set(paths)):
        raise ValueError('duplicate manifest path')
    with ZipFile(archive) as z:
        if _names(z) != set(paths):
            raise ValueError('ZIP members differ from manifest')
        for e in entries:
            p = e['path']
            is_video = p.startswith(VIDEO) and PurePosixPath(p).name == p[len(VIDEO):]
            is_obb = (p == OBB_PACK)
            if (not (is_video or is_obb) or e.get('pack') != 'video'):
                raise ValueError('invalid video/obb path or pack')
            with z.open(p) as f:
                h = hashlib.sha256()
                size = 0
                while chunk := f.read(1024 * 1024):
                    h.update(chunk)
                    size += len(chunk)
            if size != e['size'] or h.hexdigest() != e['sha256']:
                raise ValueError('video hash or size mismatch: ' + p)
        expected = ''.join('Video/' + PurePosixPath(p).name + '\t1\n'
                           for p in sorted(paths) if p.endswith('.mp4'))
        if z.read(VIDEO + 'Version.txt').decode('utf-8') != expected:
            raise ValueError('video index mismatch')
    return len(entries)


def new_output_dir(path, allowed_root):
    """Accept only a new direct child, so existing historical outputs cannot be reused."""
    path, root = Path(path).resolve(), Path(allowed_root).resolve()
    if path.parent != root:
        raise ValueError('output must be a new direct child of the allowed root')
    path.mkdir(exist_ok=False)
    return path
