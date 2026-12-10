"""Build the SEA 2.4 Dispatch candidate from the original XAPK."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
SUITE = None
XAPK = None
APK = "com.miHoYo.bh3oversea.apk"
OBB = "main.141.com.miHoYo.bh3oversea.obb"
LIB = "lib/armeabi-v7a/libil2cpp.so"
OFFSET = 0x2FB3364


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def is_signature(name):
    folder, _, leaf = name.upper().rpartition("/")
    return folder == "META-INF" and (
        leaf == "MANIFEST.MF" or leaf.startswith("SIG-") or leaf.endswith((".SF", ".RSA", ".DSA", ".EC"))
    )


def sign_apk(unsigned, aligned, candidate, keystore, alias, dev=False):
    tools = SUITE / "sdk/build-tools/35.0.0"
    java = next((SUITE / "jdk").glob("*/bin/java.exe"))
    signer = [java, "-jar", tools / "lib/apksigner.jar"]
    run(tools / "zipalign.exe", "-f", "-p", 4, unsigned, aligned)
    if dev:
        passwords = ["--ks-pass", "file:" + str(ROOT / "tools/dev-release.password"),
                     "--v4-signing-enabled", "false"]
    else:
        passwords = ["--ks-pass", "env:BH3_KEYSTORE_PASSWORD", "--key-pass", "env:BH3_KEY_PASSWORD"]
    run(*signer, "sign", "--ks", keystore, "--ks-key-alias", alias, *passwords,
        "--out", candidate, aligned)
    run(tools / "zipalign.exe", "-c", "-p", 4, candidate)
    run(*signer, "verify", "--verbose", "--print-certs", candidate)
    run(tools / "aapt.exe", "dump", "badging", candidate)


def signing_inputs(dev=False):
    if dev:
        return ROOT / "tools/dev-release.jks", "bh2018-dev"
    config = {}
    keystore = Path(config["keystore"])
    if not keystore.is_file() and keystore.drive == "E:":
        keystore = Path("H:" + str(keystore)[2:])
    if not keystore.is_file() or not all(os.environ.get(name) for name in ("BH3_KEYSTORE_PASSWORD", "BH3_KEY_PASSWORD")):
        raise RuntimeError("Local signing inputs are unavailable")

    return keystore, config["key_alias"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dev-sign", action="store_true")
    mode.add_argument("--sign", action="store_true")
    args = parser.parse_args()
    keystore, alias = signing_inputs(args.dev_sign)
    WORK.mkdir(exist_ok=True)
    staging = WORK / "sea24-stage"
    staging.mkdir()
    xapk_sha = sha(XAPK)
    assert xapk_sha == "1eb91352b4410aef96727b6b085f69d46f6a55de5d0e52cf15e0b1a4487f9ef8"
    with zipfile.ZipFile(XAPK) as outer:
        for name, member in ((APK, APK), (OBB, f"Android/obb/com.miHoYo.bh3oversea/{OBB}")):
            with outer.open(member) as source, (staging / name).open("xb") as target:
                shutil.copyfileobj(source, target, 8 * 1024 * 1024)
    obb_sha = sha(staging / OBB)
    assert obb_sha == "71c1efde4ff32c8ed6fdcd50186157ddee7a07fd57a81fb56f6cf2042399fef1"
    original = staging / APK
    patch_doc = (ROOT / "tools/phase2-controlflow-patch.md").read_text(encoding="utf-8")
    before, after = (bytes.fromhex(block) for block in re.findall(r"```text\s+([a-f0-9\s]+)```", patch_doc)[:2])
    assert len(before) == len(after) == 188
    assert [url for url in after[36:].decode("utf-16-le").split("\0") if url] == [
        "http://127.0.0.1:8080/dispatch/global", "http://127.0.0.1:8080/dispatch/region"]
    with zipfile.ZipFile(original) as source:
        native = source.read(LIB)
    original_native_sha = hashlib.sha256(native).hexdigest()
    end = OFFSET + len(before)
    assert original_native_sha == "d1640ccb856bc0b3a021c72c80a8b528bff0bbc8ac4700aa2a7ae0f1398bb6a5"
    assert native[OFFSET:end] == before
    patched = native[:OFFSET] + after + native[end:]
    patched_sha = hashlib.sha256(patched).hexdigest()
    assert patched_sha == "8e7c91c787b3f47747fee9ca51cac572c772651c91c8adb7ead8ef46d8672174"

    unsigned = staging / "unsigned.apk"
    aligned = staging / "aligned.apk"
    candidate = WORK / ("sea24-dispatch-dev.apk" if args.dev_sign else "sea24-dispatch-signed.apk")
    # The SEA ZIP uses data descriptors unsupported by the legacy raw copier.
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(unsigned, "x") as target:
        for info in source.infolist():
            if is_signature(info.filename):
                continue
            with target.open(copy.copy(info), "w") as out:
                if info.filename == LIB:
                    out.write(patched)
                else:
                    with source.open(info) as entry:
                        shutil.copyfileobj(entry, out, 1024 * 1024)
    sign_apk(unsigned, aligned, candidate, keystore, alias, args.dev_sign)

    unchanged = 0
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(candidate) as signed:
        assert signed.testzip() is None
        original_names = {n for n in source.namelist() if not is_signature(n)}
        assert original_names == {n for n in signed.namelist() if not is_signature(n)}
        for name in sorted(original_names - {LIB}):
            with source.open(name) as old, signed.open(name) as new:
                assert hashlib.file_digest(old, "sha256").digest() == hashlib.file_digest(new, "sha256").digest(), name
            unchanged += 1
        assert signed.read(LIB) == patched

    receipt = dict(xapk_sha256=xapk_sha, original_apk_sha256=sha(original),
                   original_arm_sha256=original_native_sha, patched_arm_sha256=patched_sha,
                   offset=hex(OFFSET), verified_preimage_bytes=len(before), unchanged_members=unchanged,
                   apk_sha256=sha(candidate), apk_bytes=candidate.stat().st_size, obb_sha256=obb_sha,
                   obb_bytes=(staging / OBB).stat().st_size)
    for path in (unsigned, aligned, original):
        path.unlink()
    receipt["removed_staging_files"] = [p.name for p in (unsigned, aligned, original)]
    (WORK / "sea24-build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
