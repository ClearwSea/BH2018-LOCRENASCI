"""Standalone 2.4 donor metadata & typed-row decoder (zero 1.9 dependency)."""
import struct
import resources24 as resources


class PackageObjects:
    def __init__(self, package):
        self.package, self.cache = package, {}

    def file(self, name):
        if name not in self.cache:
            data = self.package.read('assets/bin/Data/' + name)
            self.cache[name] = data, resources.serialized(data)
        return self.cache[name]

    def object(self, record):
        data, info = self.file(record['file'])
        obj = info['objects'][record['path_id']]
        return obj, data[obj['offset']:obj['offset'] + obj['size']]

    def script_type(self, record, raw):
        _, info = self.file(record['file'])
        file_id, path_id = struct.unpack_from('<iq', raw, 16)
        filename = info['externals'][file_id - 1].rsplit('/', 1)[-1] if file_id else record['file']
        obj, script = self.object({'file': filename, 'path_id': path_id})
        if obj['class'] != 115:
            raise ValueError('Config ScriptableObject does not refer to a MonoScript')
        reader = resources.Reader(script)
        reader.string()
        reader.pos += 20  # Execution order and properties hash.
        name, namespace, assembly = (reader.string() for _ in range(3))
        if assembly != 'Assembly-CSharp.dll':
            raise ValueError('Unexpected source config assembly')
        return '.'.join(part for part in (namespace, name) if part)


class SourceTypedDecoder:
    """Decode inspected 2.4 typed rows for composite fields absent in TSV cells."""
    def __init__(self, package):
        self.binary = package.read('lib/x86/libil2cpp.so')
        self.metadata = package.read('assets/bin/Data/Managed/Metadata/global-metadata.dat')
        header = struct.unpack_from('<64I', self.metadata)
        if header[1] != 23 or struct.unpack_from('<II', self.binary, 0x42520e8) != (93237, 0x409d890):
            raise ValueError('Not the inspected 2.4 reference metadata/type registration')
        self.strings, self.field_table = header[6], header[24]
        self.types = [struct.unpack_from('<20I8H2I', self.metadata, header[40] + offset)
                      for offset in range(0, header[41], 104)]
        self.names = {self.name(index): index for index in range(len(self.types))}
        self.cache = {}

    def string(self, index):
        start = self.strings + index
        return self.metadata[start:self.metadata.index(0, start)].decode('utf-8')

    def name(self, index):
        typ = self.types[index]
        return '.'.join(part for part in (self.string(typ[1]), self.string(typ[0])) if part)

    def fields(self, index):
        if index not in self.cache:
            typ, result = self.types[index], []
            for field in range(typ[12], typ[12] + typ[22]):
                name, native_type, _, _ = struct.unpack_from('<4I', self.metadata, self.field_table + field * 16)
                pointer = struct.unpack_from('<I', self.binary, 0x409d890 + native_type * 4)[0]
                _, flags = struct.unpack_from('<II', self.binary, pointer)
                if not flags & 0x10:
                    result.append((self.string(name), pointer))
            self.cache[index] = tuple(result)
        return self.cache[index]

    def value(self, reader, pointer):
        data, flags = struct.unpack_from('<II', self.binary, pointer)
        kind = (flags >> 16) & 0xff
        if kind == 0x0e:
            return reader.string()
        if kind == 0x02:
            value = reader.read('B')
            if value not in (0, 1):
                raise ValueError('Invalid source serialized Boolean')
            reader.align()
            return bool(value)
        primitive = {0x03: 'H', 0x04: 'b', 0x05: 'B', 0x06: 'h', 0x07: 'H',
                     0x08: 'i', 0x09: 'I', 0x0a: 'q', 0x0b: 'Q', 0x0c: 'f', 0x0d: 'd'}
        if kind in primitive:
            value = reader.read(primitive[kind])
            if kind < 0x08:
                reader.align()
            return value
        if kind in (0x15, 0x1d):
            if kind == 0x15:
                definition, inst = struct.unpack_from('<II', self.binary, data)
                count, argv = struct.unpack_from('<II', self.binary, inst)
                if self.name(definition) != 'System.Collections.Generic.List`1' or count != 1:
                    raise ValueError('Unsupported source serialized generic field')
                element = struct.unpack_from('<I', self.binary, argv)[0]
            else:
                element = data
            count = reader.read('i')
            if not 0 <= count <= len(reader.data) // 4:
                raise ValueError('Invalid source serialized array length')
            result = [self.value(reader, element) for _ in range(count)]
            reader.align()
            return result
        if kind in (0x11, 0x12):
            members = self.fields(data)
            if any(name == 'value__' for name, _ in members):
                return reader.read('i')
            return {name: self.value(reader, member) for name, member in members}
        raise ValueError(f'Unsupported source serialized kind {kind:#x}')

    def rows(self, raw, row_name, row_spans=None):
        row_index = self.names[row_name]
        reader = resources.Reader(raw, 28)
        reader.string()
        count = reader.read('i')
        if not 0 <= count <= len(raw) // 4:
            raise ValueError('Invalid source typed row count')
        values = []
        for _ in range(count):
            start = reader.pos
            values.append({name: self.value(reader, pointer)
                           for name, pointer in self.fields(row_index)})
            if row_spans is not None:
                row_spans.append((start, reader.pos))
        path = reader.string()
        if reader.pos != len(raw) or not path.startswith('_ExcelOutputAsset/'):
            raise ValueError('Source typed row schema did not consume the exact object boundary')
        return values

