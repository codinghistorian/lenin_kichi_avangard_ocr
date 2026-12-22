"""Offline review of the repository's static JPEG / TIFF newspaper scans on macOS.

Run with installed Python in isolated mode (-IB). No networking or downloads.
Each input is read from one inherited descriptor after sandbox self-tests.
Only bounded, fixed-format pixel planes cross the decoder boundary.
"""
import argparse
import ctypes as C
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import re
import resource
import socket
import stat
import struct
import subprocess as sp
import sys
import tempfile
import warnings

ROOT = Path(__file__).resolve().parents[1]
PILOT = (
    'seonbong/1932.01.10-1.jpg', 'seonbong/1932.02.08-2.jpg', 'seonbong/1932.04.18-4.jpg',
    'lenin_kichi/1952/1952-01-03-01.tif', 'lenin_kichi/1952/1952-03-05-03.tif',
    'lenin_kichi/1953/1953-03-06-05.tif',
)
CLEAN = {'HOME':'/var/empty','PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'}
MAX_INPUT = 16 * 1024**2
MAX_PIXELS = 80_000_000
LIMIT = 3 * MAX_PIXELS + 4096
SHA = hashlib.sha256


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sandbox():
    require(sys.platform == 'darwin' and sys.flags.isolated and not sys.flags.optimize, 'need macOS python3 -IB')
    for key, value in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, 35), (resource.RLIMIT_FSIZE, LIMIT)):
        resource.setrlimit(key, (value, value))
    fn = C.CDLL('/usr/lib/libsandbox.1.dylib').sandbox_init
    fn.argtypes = [C.c_char_p, C.c_uint64, C.POINTER(C.c_char_p)]
    fn.restype = C.c_int
    require(fn(b'(version 1)(deny default)', 0, C.byref(C.c_char_p())) == 0, 'sandbox init')
    try:
        os.open('/bin/sh', os.O_RDONLY)
    except PermissionError:
        pass
    else:
        raise RuntimeError('unconfined read')
    try:
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
    except PermissionError:
        pass
    else:
        raise RuntimeError('unconfined socket')


def local_definitions():
    # Directly check Apple's signed manifest. The legacy omit rules on this data
    # bundle prevent a generic codesign --strict check of the whole bundle.
    active = Path('/private/var/protected/xprotect/XProtect.bundle/Contents')
    signed = Path('/Library/Apple/System/Library/CoreServices/XProtect.bundle/Contents')
    signature = signed / '_CodeSignature'
    info = plistlib.loads((active/'Info.plist').read_bytes())
    require(dt.timedelta(0) <= dt.datetime.now(dt.UTC).replace(tzinfo=None) - info['InstallationTime']
            <= dt.timedelta(days=14), 'review XProtect definition freshness')
    version = info['CFBundleShortVersionString']
    roots = sp.check_output(['/usr/bin/security','find-certificate','-a','-c','Apple Root CA','-p',
                             '/System/Library/Keychains/SystemRootCertificates.keychain'], env=CLEAN, timeout=8)
    directory = sp.check_output(['/usr/local/bin/openssl','cms','-verify','-binary','-inform','DER',
        '-in',str(signature/'CodeSignature'),'-content',str(signature/'CodeDirectory'),'-CAfile','/dev/stdin',
        '-purpose','any'],env=CLEAN,input=roots,timeout=8,stderr=sp.PIPE)
    catalog = (signature/'CodeResources').read_bytes()
    offset = struct.unpack_from('>I',directory,16)[0]
    require(directory[36:38] == bytes([20,1]) and b'com.apple.XProtect\0' in directory and
            hashlib.sha1(catalog).digest() == directory[offset-60:offset-40] and
            hashlib.sha1((signed/'Info.plist').read_bytes()).digest() == directory[offset-20:offset] and
            plistlib.loads((signed/'Info.plist').read_bytes())['CFBundleShortVersionString'] == version,
            'XProtect catalog does not match verified directory')
    files = plistlib.loads(catalog)['files2']
    rules = {}
    for key in ['Resources/XProtect.yara','Resources/XPScripts.yr']:
        data = (active/key).read_bytes()
        require(SHA(data).digest() == files[key]['hash2'] and data == (signed/key).read_bytes(),
                'rule bytes differ from signed resource')
        rules[Path(key).name] = data
    return version, rules


class Scanner:
    callback = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_void_p, C.c_void_p)

    def __init__(self):
        self.lib = C.CDLL('/System/Library/PrivateFrameworks/yara.framework/yara')
        self.version, self.definitions = local_definitions()

    def scan(self, rules, data):
        compiler, compiled = C.c_void_p(), C.c_void_p()
        lib = self.lib
        require(lib.yr_compiler_create(C.byref(compiler)) == 0, 'YARA creation failed')
        require(lib.yr_compiler_add_string(compiler, rules, None) == 0, 'YARA compile failed')
        require(lib.yr_compiler_get_rules(compiler, C.byref(compiled)) == 0, 'YARA rules unavailable')
        msgs = []
        @self.callback
        def record(ctx, msg, detail, user):
            msgs.append(msg)
            return 0
        rc = lib.yr_rules_scan_mem(compiled, data, C.c_size_t(len(data)), 0, record, None, 12)
        lib.yr_rules_destroy(compiled)
        lib.yr_compiler_destroy(compiler)
        require(rc == 0 and msgs and msgs[-1] == 3 and len(msgs)>1 and set(msgs) <= {1,2,3,4,5},
                'inconclusive YARA scan')
        return 1 in msgs

    def probe(self):
        require(self.lib.yr_initialize() == 0, 'YARA unavailable')
        probe = b'rule Positive { strings: $x="test-only:pilot" condition: $x }'
        require(self.scan(probe, b'test-only:pilot') and not self.scan(probe, b'other'), 'scanner probe failed')

    def check(self, data):
        for rule in self.definitions.values():
            require(not self.scan(rule, data), 'Apple malware rule matched')


def worker(mode, suffix, git_blob):
    from PIL import Image, JpegImagePlugin, TiffImagePlugin
    Image.init()
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter('error')
    scanner = Scanner()
    sandbox()
    scanner.probe()
    data = sys.stdin.buffer.read(MAX_INPUT+1)
    require(0 < len(data) <= MAX_INPUT, 'size')
    require(hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest() == git_blob, 'changed source')
    scanner.check(data)
    fmt = {'jpg':'JPEG', 'tif':'TIFF'}[suffix]
    require(data[:4] in (b'II*\0',b'MM\0*') if fmt=='TIFF' else data.startswith(b'\xff\xd8\xff'),
            'unexpected magic')
    require(not re.search(rb'(?i)<script|javascript:|powershell\.exe|<iframe|%PDF-|PK\x03\x04.{2}[\x00-\x01]\x00.{18}\x00\x00\x00\x00|ignore previous instructions', data), 'unexpected embedded content')
    im = Image.open(io.BytesIO(data), formats=[fmt])
    require(im.format == fmt and getattr(im, 'n_frames', 1) == 1, 'unexpected type or multiple frames')
    w,h = im.size
    require(0 < w <= 16000 and 0 < h <= 16000 and w*h <= MAX_PIXELS and im.mode in ('1','L','RGB'), 'dimensions/mode')
    meta = dict(width=w,height=h,mode=im.mode,frame=1,sha256=SHA(data).hexdigest(),git_blob=git_blob,
                xprotect=scanner.version, rules={k:SHA(v).hexdigest() for k,v in scanner.definitions.items()})
    if fmt == 'TIFF':
        meta['tags'] = sorted(im.tag_v2)
        meta['compression'] = int(im.tag_v2.get(259,1))
    else:
        meta['markers'] = [(k,len(b)) for k,b in im.applist if re.fullmatch('APP[0-9]{1,2}|COM',k)]
    if mode == 'release':
        check_structure(data, im)
        im.load()
        pixels = im.tobytes()
        meta['pixel_sha256'] = SHA(pixels).hexdigest()
    sys.stdout.buffer.write(json.dumps(meta).encode()+b'\n')
    if mode == 'release':
        sys.stdout.buffer.write(pixels)


def identity(source):
    stem = Path(source).stem.replace('.', '-')
    return source.split('/')[0]+'-'+stem[:10]+'-'+str(int(stem[11:]))


def valid_source(source):
    return re.fullmatch(r'(?:seonbong/1932\.\d{2}\.\d{2}-[1-9]\.jpg|'
                        r'lenin_kichi/(195[23])/\1-\d{2}-\d{2}-0[1-9]\.tif)', source, flags=re.ASCII)


def inspect(source, mode, approved_batch=False):
    require(valid_source(source) and (source in PILOT or approved_batch), 'outside designated batch')
    path = ROOT / source
    require(path.resolve() == path, 'symlink')
    record = sp.check_output(['/usr/bin/git','ls-files','-s','--',source],cwd=ROOT,env=CLEAN).decode().split()
    require(len(record)==4 and record[0]=='100644' and record[2:]==['0',source], 'unexpected index entry')
    blob = record[1]
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as src, tempfile.TemporaryFile() as out:
        st = os.fstat(src.fileno())
        require(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= MAX_INPUT and st.st_nlink == 1, 'input file type/size')
        proc = sp.run([sys.executable,'-IB',str(Path(__file__).resolve()),'_worker',mode,path.suffix[1:],blob],
                      cwd='/',close_fds=True,env=CLEAN,timeout=48,stdin=src,stdout=out,stderr=sp.PIPE)
        if proc.returncode:
            last = proc.stderr.splitlines()[-1:] or [b'worker failed']
            allowed = re.fullmatch(rb'[A-Za-z]+Error: [A-Za-z0-9 ./_-]{1,100}',last[0])
            lines = re.findall(rb'File "[^"]+", line ([0-9]+)',proc.stderr)
            raise ValueError(last[0].decode() if allowed else f'sandbox rejected input ({proc.returncode}, {lines})')
        out.seek(0)
        meta = json.loads(out.readline(4096))
        require(meta['git_blob'] == blob and re.fullmatch('[a-f0-9]{64}',meta['sha256']), 'identity')
        meta['source'] = source
        if mode == 'release':
            publish(meta,out)
        return meta


def check_structure(data, im):
    if im.format == 'TIFF':
        tags = im.tag_v2
        require(set(tags) <= {256,257,258,259,262,266,273,274,277,278,279,282,283,284,296,305,306} and
                im.mode == '1' and tags[259] == 4 and tags.get(274,1) == 1, 'unexpected TIFF profile')
        for key in (305,306):
            require(re.fullmatch(r'[A-Za-z0-9 :./_()\-]{0,100}',tags.get(key,'')), 'unexpected TIFF metadata')
        offsets, counts = tags[273], tags[279]
        require(0 < len(offsets) == len(counts) <= im.height and
                all(8 <= o < o+c <= bound for o,c,bound in zip(offsets,counts,(*offsets[1:],len(data)))),
                'invalid strip extent')
        order = '<' if data[:2] == b'II' else '>'
        ifd = struct.unpack_from(order+'I',data,4)[0]
        n = struct.unpack_from(order+'H',data,ifd)[0]
        end = ifd + 6 + 12*n
        require(n==len(tags) and end<=len(data) and data[end-4:end]==bytes(4), 'unexpected TIFF directory')
        extents = [(0,8),(ifd,end)] + [(o,o+c) for o,c in zip(offsets,counts)]
        for i in range(n):
            tag,t,count,ptr = struct.unpack_from(order+'HHII',data,ifd+2+12*i)
            size = {1:1,2:1,3:2,4:4,5:8}[t]*count
            require(tag in tags and size<=65536,'unexpected TIFF field')
            if size>4:
                extents.append((ptr,ptr+size))
        previous = 0
        for lo,hi in sorted(extents):
            require(previous<=lo<=previous+8 and hi<=len(data) and not any(data[previous:lo]),'unaccounted TIFF bytes')
            previous = hi
        require(previous==len(data),'trailing TIFF bytes')
    else:
        require(im.mode=='RGB' and data.endswith(b'\xff\xd9') and
                [k for k,_ in im.applist] == ['APP0','APP1','APP13','APP1','APP14'], 'unexpected JPEG profile')
        jfif,exif,photoshop,xmp,adobe = [b for _,b in im.applist]
        require(jfif.startswith(b'JFIF\0') and len(jfif)==14 and adobe.startswith(b'Adobe') and len(adobe)==12
                and exif.startswith(b'Exif\0\0') and photoshop.startswith(b'Photoshop 3.0\0')
                and xmp.startswith(b'http://ns.adobe.com/xap/1.0/\0'), 'unknown application marker')
        require(im.getexif().get(274,1) == 1,'orientation')
        # Discard all metadata, including embedded thumbnails. Allow only namespace URIs.
        for payload in [exif,photoshop,xmp]:
            require(len(payload)<32768 and not re.search(
                rb'(?i)<!DOCTYPE|<!ENTITY|file:|ftp:|data:text|<html|\.exe\b|\.command\b|#!/|PK\x03\x04|'
                rb'\x1f\x8b\x08|Rar!|7z\xbc\xaf\x27\x1c|(?:https?:)//(?!(?:ns\.adobe\.com|www\.w3\.org|purl\.org|'
                rb'cipa\.jp|ns\.useplus\.org|iptc\.org|www\.iptc\.org)/)',payload), 'unexpected metadata content')
        # Check the complete baseline JPEG structure (including entropy stream).
        pos, scans = 2, 0
        while pos < len(data):
            require(data[pos]==255, 'JPEG marker')
            marker = data[pos+1]
            pos+=2
            if marker==217:
                break
            require(marker in (192,196,218,219,221,224,225,237,238),'unsupported JPEG segment')
            length = struct.unpack_from('>H',data,pos)[0]
            require(length>=2 and pos+length <= len(data),'JPEG length')
            pos+=length
            if marker==218:
                scans+=1
                end = re.search(b'\xff[^\x00\xd0-\xd7]',data[pos:])
                require(end is not None,'JPEG end')
                pos+=end.start()
        require(pos==len(data) and scans==1,'trailing JPEG data')


def publish(meta,stream):
    from PIL import Image
    width,height,mode = meta['width'],meta['height'],meta['mode']
    require(0<width<=16000 and 0<height<=16000 and width*height<=MAX_PIXELS,'invalid raster')
    stride = {'RGB':width*3,'L':width,'1':(width+7)//8}[mode]
    pixels = stream.read(height*stride+1)
    require(len(pixels)==height*stride and SHA(pixels).hexdigest()==meta['pixel_sha256'],'raster handoff')
    ident = identity(meta['source'])
    png = ROOT / 'reviewed' / (ident+'.png')
    report = ROOT / 'reports' / 'releases' / (ident+'.json')
    png.parent.mkdir(exist_ok=True)
    report.parent.mkdir(exist_ok=True,parents=True)
    require(png.resolve()==png and report.resolve()==report, 'unsafe output path')
    out = io.BytesIO()
    Image.frombytes(mode,(width,height),pixels).save(out,format='PNG',compress_level=3)
    payload = out.getvalue()
    with Image.open(io.BytesIO(payload), formats=['PNG']) as check:
        require(not check.info and check.mode == mode and check.size == (width,height) and check.tobytes()==pixels,
                'pixel round trip')
    meta.update(image=png.relative_to(ROOT).as_posix(),image_sha256=SHA(payload).hexdigest(),
                reviewed_at=dt.datetime.now(dt.UTC).isoformat(), provenance='South Korean public archive (owner supplied)',
                checks=['Seatbelt deny-default with probes', 'Git blob identity', 'local XProtect YARA and XPScripts with self-test',
                        'size, frame and format checks', 'metadata screening and discard', 'pixel-only PNG round trip and SHA-256'],
                limitations='No independent archive digest or publisher signature supplied. No claim of complete malware detection.')
    if not png.exists():
        with png.open('xb') as fp:
            fp.write(payload)
    require(SHA(png.read_bytes()).hexdigest()==meta['image_sha256'],'changed PNG')
    if report.exists():
        prior = json.loads(report.read_text())
        require(all(prior[k]==meta[k] for k in ['source','sha256','image_sha256','git_blob']), 'conflicting release')
    else:
        with report.open('x') as fp:
            json.dump(meta,fp,indent=2)
            fp.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['inspect','release'])
    parser.add_argument('files',nargs='*',help='explicit repository-relative scan paths')
    parser.add_argument('--approved-batch',action='store_true',
                        help='process named files outside the pilot after its review')
    args = parser.parse_args()
    if args.approved_batch and not args.files:
        parser.error('name the approved batch explicitly')
    if not all(valid_source(f) and (args.approved_batch or f in PILOT) for f in args.files):
        parser.error('unsupported or non-pilot file')
    failed = False
    for source in args.files or PILOT:
        try:
            result = inspect(source,args.mode,args.approved_batch)
            print(source,result['width'],result['height'],result['mode'],result.get('tags',result.get('markers')),result.get('compression'),flush=True)
        except Exception as e:
            failed = True
            print(source, str(e),file=sys.stderr)
            log = ROOT / 'reports' / 'blocked.jsonl'
            require(log.resolve()==log,'unsafe log path')
            log.parent.mkdir(exist_ok=True)
            with log.open('a') as out:
                out.write(json.dumps(dict(utc=dt.datetime.now(dt.UTC).isoformat(),source=source,
                    mode=args.mode,result='blocked',reason=type(e).__name__))+'\n')
    return int(failed)


if __name__=='__main__':
    if sys.argv[1:2] == ['_worker']:
        worker(*sys.argv[2:])
    else:
        raise SystemExit(main())
