"""Read metadata definitions, protocol constants and ARMv7 ELF locations."""
import hashlib
import json
import re
import struct
import sys
import zipfile
from collections import Counter
from contextlib import ExitStack

METADATA = "assets/bin/Data/Managed/Metadata/global-metadata.dat"
ARM = "lib/armeabi-v7a/"


def records(data, offset, size, fmt):
    return list(struct.iter_unpack(fmt, memoryview(data)[offset:offset + size]))


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Elf:
    def __init__(self, data):
        self.data = data
        ident, _, machine, _, _, ph, sh, flags, _, phsize, phcount, shsize, shcount, _ = (
            struct.unpack_from("<16sHHIIIIIHHHHHH", data))
        if ident[:6] != b"\x7fELF\x01\x01" or machine != 40:
            raise ValueError("Expected LE ELF32 ARM")
        self.flags = flags
        self.loads = [p for p in records(data, ph, phsize * phcount, "<8I") if p[0] == 1]
        self.sections = records(data, sh, shsize * shcount, "<10I")

    def offset(self, addr, length=1, executable=False):
        for _, offset, start, _, size, _, flags, _ in self.loads:
            if start <= addr and addr + length <= start + size and (not executable or flags & 1):
                return offset + addr - start
        raise ValueError(f"Address {addr:#x} has no suitable file-backed PT_LOAD")

    def evidence(self, address):
        offset = self.offset(address & ~1, 16, executable=True)
        return dict(va=hex(address), file_offset=hex(offset), bytes=self.data[offset:offset + 16].hex())

    def exports(self, pattern):
        output = {}
        for section in self.sections:
            if section[1] != 11:
                continue
            strings = self.sections[section[6]][4]
            for name, value, size, info, _, index in records(self.data, section[4], section[5], "<IIIBBH"):
                if not index or info & 15 != 2 or size < 16:
                    continue
                name = self.data[strings + name:self.data.index(0, strings + name)].decode()
                if re.search(pattern, name, re.I):
                    output[name] = self.evidence(value)
        return output


def inspect(archive, extra_entrypoint=None):
    data = archive.read(METADATA)
    h = struct.unpack_from("<64I", data)
    v23 = h[:2] == (0xFAB11BAF, 23)
    if not v23 and h[:2] != (2471292, 596312):
        raise ValueError("Unrecognized metadata layout")
    types = records(data, h[40], h[41] if v23 else h[42] - h[40],
                    "<20I8H2I" if v23 else "<24I8H2I")
    fields = records(data, h[24], h[25], "<4I")
    methods = records(data, h[12], h[13], "<12I4H")
    defaults = {f: (t, v) for f, t, v in records(data, h[16], h[17], "<3I")}
    byval = {t[3]: t for t in types}
    native = Elf(archive.read(ARM + "libil2cpp.so"))
    count = max(m[6] for m in methods if m[6] != 0xFFFFFFFF) + 1
    candidates = []
    for match in re.finditer(re.escape(struct.pack("<I", count)), native.data):
        pos = match.start()
        if pos % 4 or pos + 8 > len(native.data):
            continue
        addr, = struct.unpack_from("<I", native.data, pos + 4)
        try:
            offset = native.offset(addr, count * 4)
            for index in (0, count // 2, count - 1):
                pointer, = struct.unpack_from("<I", native.data, offset + index * 4)
                native.offset(pointer & ~1, 16, executable=True)
        except ValueError:
            continue
        candidates.append((pos, offset, addr))
    if len(candidates) != 1:
        raise ValueError(f"Ambiguous method registration: {candidates}")
    pos, table, addr = candidates[0]
    registration = dict(file_offset=hex(pos), bytes=native.data[pos:pos + 8].hex(),
                        method_count=count, table_va=hex(addr), table_offset=hex(table))
    mapped = 0
    for (pointer,) in records(native.data, table, count * 4, "<I"):
        if pointer:
            native.offset(pointer & ~1, 16, executable=True)
            mapped += 1
    registration["executable_entries"] = mapped

    def string(index):
        start = h[6] + index
        if not h[6] <= start < h[6] + h[7]:
            raise ValueError("String offset outside metadata string heap")
        return data[start:data.index(0, start, h[6] + h[7])].decode()

    readers, protocol, entrypoints = {}, {}, {}
    for i, t in enumerate(types):
        name, namespace = string(t[0]), string(t[1])
        full = ".".join(filter(None, (namespace, name)))
        fs, ms, fc, mc = (12, 13, 22, 20) if v23 else (16, 17, 26, 24)
        member_methods = methods[t[ms]:t[ms] + t[mc]]
        member_fields = range(t[fs], t[fs] + t[fc])
        if name.endswith("DataReader"):
            readers[full] = dict(type_index=i, fields=[string(fields[f][0]) for f in member_fields],
                                 methods=[string(m[0]) for m in member_methods])
        if name == "CmdId" and t[5] in byval:
            owner = byval[t[5]]
            if string(owner[1]) == "proto":
                for f in member_fields:
                    if string(fields[f][0]) == "CMD_ID" and f in defaults:
                        kind, index = defaults[f]
                        if kind != 7:
                            raise ValueError(f"Unexpected CMD_ID type index {kind}")
                        offset = h[18] + index
                        if not 0 <= index <= h[19] - 4:
                            raise ValueError("CMD_ID outside default value data")
                        protocol[string(owner[0])] = dict(
                            id=struct.unpack_from("<I", data, offset)[0],
                            metadata_offset=hex(offset), bytes=data[offset:offset + 4].hex(),
                            fields=[string(fields[j][0]) for j in range(owner[fs], owner[fs] + owner[fc])])
        for method_number, m in enumerate(member_methods, t[ms]):
            method = string(m[0])
            if not (("Dispatch" in method and re.search("Connect|Url|URL", method)) or
                    ("DispatchServer>" in name and method == "MoveNext") or
                    (re.search("SDK|Account|Login", name, re.I) and
                     re.fullmatch(r"(Init|Initialize|Login|OnLogin|Logout|OnLoginSuccess|OnLoginFail)", method)) or
                    (extra_entrypoint is not None and extra_entrypoint(full, method))):
                continue
            evidence = dict(type_index=i, method_index=m[6], metadata_offset=hex(h[12] + method_number * 56))
            if table is not None and m[6] < count:
                pointer, = struct.unpack_from("<I", native.data, table + m[6] * 4)
                if pointer:
                    evidence.update(native.evidence(pointer))
            entrypoints.setdefault(full + "::" + method, []).append(evidence)
    sdks = {}
    for path in archive.namelist():
        if path.startswith(ARM) and re.search(r"lib(gpg|NativeExport|Bugly|GCloudVoice)\.so$", path):
            sdk = Elf(archive.read(path))
            sdks[path] = dict(size=len(sdk.data), sha256=sha(sdk.data),
                              exports=sdk.exports(r"^JNI_OnLoad$|^Java_|SignIn|Authorization"))
    return dict(metadata=dict(size=len(data), sha256=sha(data), header=data[:8].hex(), types=len(types)),
                arm=dict(size=len(native.data), sha256=sha(native.data), flags=hex(native.flags),
                         exports=native.exports(r"^il2cpp_init$|^JNI_OnLoad$|^il2cpp_domain_get$"),
                         registration=registration, libraries=[n for n in archive.namelist() if n.startswith(ARM)],
                         sdk=sdks), readers=readers, protocol=protocol, entrypoints=entrypoints)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    results = {}
    for label, path in zip(("client19", "client24", "sea24"), sys.argv[1:], strict=True):
        with ExitStack() as stack:
            archive = stack.enter_context(zipfile.ZipFile(path))
            if label == "sea24":
                nested = stack.enter_context(archive.open("com.miHoYo.bh3oversea.apk"))
                archive = stack.enter_context(zipfile.ZipFile(nested))
            results[label] = inspect(archive)
    print(json.dumps(results, ensure_ascii=False, indent=2))


