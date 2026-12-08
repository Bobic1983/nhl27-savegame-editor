"""Read-only EA DB08 table/field reader; table storage order may vary."""
from dataclasses import dataclass
import struct


@dataclass(frozen=True)
class DBField:
    name:str
    kind:int
    bit:int
    width:int

    def read_int(self,row):
        if self.kind!=3 or self.bit+self.width>len(row)*8:raise ValueError('Invalid integer field.')
        return (int.from_bytes(row,'little')>>self.bit)&((1<<self.width)-1)


@dataclass(frozen=True)
class DBTable:
    name:str
    offset:int
    data:bytes
    row_size:int
    row_count:int
    row_start:int
    fields:dict

    @property
    def capacity(self):
        return struct.unpack_from('<H', self.data, 20)[0]

    @property
    def deleted_count(self):
        return struct.unpack_from('<H', self.data, 24)[0]

    def is_deleted(self, index):
        row = self.row(index)
        bit = struct.unpack_from('<I', self.data, 12)[0]
        if bit == 0xFFFFFFFF:
            return False
        if bit >= self.row_size*8:
            raise ValueError('Deletion marker outside row: '+self.name)
        return bool((int.from_bytes(row, 'little') >> bit) & 1)

    def active_indices(self):
        """Header +22 includes tombstones; +24 counts deleted occupied rows."""
        return (i for i in range(self.row_count) if not self.is_deleted(i))

    def free_indices(self):
        """Follow the native free-row chain; deleted keys store the next index."""
        head = struct.unpack_from('<H', self.data, 26)[0]
        seen = set()
        result = []
        while head != 65535:
            if head >= self.row_count or head in seen or not self.is_deleted(head):
                raise ValueError('Invalid deleted-row chain: '+self.name)
            seen.add(head)
            result.append(head)
            head = struct.unpack_from('<H', self.row(head))[0]
        if len(result) != self.deleted_count:
            raise ValueError('Deleted-row count mismatch: '+self.name)
        return result

    def row(self,index):
        if not 0<=index<self.row_count:raise ValueError('Database row outside occupied range.')
        start=self.row_start+index*self.row_size
        return self.data[start:start+self.row_size]


def crc32_mpeg2(data):
    """CRC-32/MPEG-2 (Poly 0x04C11DB7, Init 0xFFFFFFFF, nicht gespiegelt, kein End-XOR)."""
    crc=0xFFFFFFFF
    for byte in data:
        crc^=byte<<24
        for _ in range(8):
            crc=((crc<<1)^0x04C11DB7)&0xFFFFFFFF if crc&0x80000000 else (crc<<1)&0xFFFFFFFF
    return crc


# Tabellenkopf: CRC-32/MPEG-2 über Kopf +4..+35, gespeichert bei +36 (26.11.2026, alle Tabellen der Stock-DB
# und nativer Saves). Deckt u. a. Zeilenzahl +22, gelöschte Zeilen +24 und Freilistenkopf +26 ab.
HEADER_CRC_SPAN=(4,36)
HEADER_CRC_AT=36


def header_crc(data,table_offset):
    return crc32_mpeg2(data[table_offset+HEADER_CRC_SPAN[0]:table_offset+HEADER_CRC_SPAN[1]])


def update_header_crc(buffer,table_offset):
    """Nach jeder Änderung an Kopf +4..+35 aufrufen (buffer = bytearray der ganzen Datenbank)."""
    struct.pack_into('<I',buffer,table_offset+HEADER_CRC_AT,header_crc(buffer,table_offset))


def check_header_crcs(data):
    """Wirft ValueError, wenn ein Tabellenkopf eine falsche CRC trägt. Liefert die Zahl geprüfter Tabellen."""
    found=tables(data)
    for name,t in found.items():
        if header_crc(data,t.offset)!=struct.unpack_from('<I',data,t.offset+HEADER_CRC_AT)[0]:
            raise ValueError('Kopf-Prüfsumme der Datenbanktabelle falsch: '+name)
    return len(found)


# Tabellendaten-CRC (28.11.2026, Kaderwechsel „Speichern fehlgeschlagen“): Hinter jeder Tabelle (in Speicherreihenfolge)
# stehen 4 Byte CRC-32/MPEG-2 über deren Bytes +40 bis Tabellenende. Sie liegen an der Startadresse der folgenden
# Tabelle (also in deren tables()-Rohdaten +0..+3), bei der letzten Tabelle in den letzten 4 Byte der Datenbank.
# Belegt: alle 33 Tabellen in T0, R0, N0 korrekt; jede Editor-Änderung an einer Tabelle ließ sie veraltet.
def data_crc_spans(data):
    """[(name, start, end)]: CRC über data[start+40:end], gespeichert bei data[end:end+4]."""
    if len(data)<24 or data[:4]!=b'DB\0\x08':raise ValueError('Unsupported EA database header.')
    count=struct.unpack_from('<I',data,16)[0]
    if not 0<count<=4096 or 24+count*8>len(data):raise ValueError('Invalid table directory.')
    base=24+count*8
    entries=sorted((struct.unpack_from('<I',data,28+8*i)[0],data[24+8*i:28+8*i].decode('ascii')) for i in range(count))
    spans=[]
    for i,(relative,name) in enumerate(entries):
        start=base+relative;end=base+entries[i+1][0] if i+1<count else len(data)-4
        if not start+40<=end<=len(data)-4:raise ValueError('Tabellengrenzen ungültig: '+name)
        spans.append((name,start,end))
    return spans


def update_data_crcs(buffer):
    """Alle Tabellendaten-CRCs neu schreiben (buffer = bytearray der ganzen Datenbank). Liefert die geänderten Tabellen."""
    changed=[]
    for name,start,end in data_crc_spans(buffer):
        crc=struct.pack('<I',crc32_mpeg2(bytes(buffer[start+40:end])))
        if bytes(buffer[end:end+4])!=crc:
            buffer[end:end+4]=crc;changed.append(name)
    return changed


def check_data_crcs(data):
    """Wirft ValueError bei falscher Tabellendaten-CRC. Liefert die Zahl geprüfter Tabellen."""
    spans=data_crc_spans(data)
    for name,start,end in spans:
        if struct.pack('<I',crc32_mpeg2(data[start+40:end]))!=data[end:end+4]:
            raise ValueError('Daten-Prüfsumme der Datenbanktabelle falsch: '+name)
    return len(spans)


def tables(data,selected=None):
    if len(data)<24 or data[:4]!=b'DB\0\x08':raise ValueError('Unsupported EA database header.')
    count=struct.unpack_from('<I',data,16)[0]
    if not 0<count<=4096 or 24+count*8>len(data):raise ValueError('Invalid table directory.')
    base=24+count*8;entries=[]
    for i in range(count):
        name,offset=struct.unpack_from('<4sI',data,24+8*i)
        name=name.decode('ascii')
        if not 0<=offset<len(data)-base:raise ValueError('Table outside payload.')
        entries.append((name,offset))
    if len({name for name,_ in entries})!=count or len({offset for _,offset in entries})!=count:
        raise ValueError('Duplicate table directory entry.')
    entries.sort(key=lambda item:item[1]);result={}
    for i,(name,relative) in enumerate(entries):
        if selected is not None and name not in selected:continue
        offset=base+relative;end=base+entries[i+1][1] if i+1<count else len(data)-2
        raw=data[offset:end]
        if len(raw)<40:raise ValueError('Truncated table header.')
        row_size=struct.unpack_from('<I',raw,8)[0];row_count=struct.unpack_from('<H',raw,22)[0]
        # Only the low byte counts field descriptors; YQjP/OYPk/FPxk/YQgr use the upper bytes.
        fields_count=raw[28];row_start=40+fields_count*16
        if not 0<row_size<=65536 or row_start>len(raw) or row_start+row_count*row_size>len(raw):
            raise ValueError('Row layout outside table: '+name)
        fields={}
        for j in range(fields_count):
            kind,bit,key,width=struct.unpack_from('<II4sI',raw,40+j*16);key=key.decode('latin1')
            if key in fields or not 0<width or bit+width>row_size*8:raise ValueError('Invalid field: '+name+'.'+key)
            fields[key]=DBField(key,kind,bit,width)
        result[name]=DBTable(name,offset,raw,row_size,row_count,row_start,fields)
    return result
