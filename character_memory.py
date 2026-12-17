"""Local persistent cast presets; no API calls."""
import sqlite3, json, hashlib, zipfile, warnings
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from io import BytesIO
from PIL import Image

class CharacterMemory:
    def __init__(self, base):
        self.path=Path(base)/'data'/'character_memory.db'
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS casts (id TEXT PRIMARY KEY, name TEXT, description TEXT, voices TEXT, image BLOB, created TEXT, origin TEXT, demo INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS uses (id TEXT, project TEXT, created TEXT, PRIMARY KEY(id,project))')
    def save(self,name,description,voices,image,origin,demo):
        if not name.strip() or not description.strip(): raise ValueError('名稱與角色設定必填')
        with Image.open(BytesIO(image)) as im:
            buf=BytesIO(); im.convert('RGB').save(buf,format='PNG'); image=buf.getvalue()
        ident=uuid4().hex
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO casts VALUES (?,?,?,?,?,?,?,?)',(ident,name.strip(),description,json.dumps(voices,ensure_ascii=False),image,datetime.now(timezone.utc).isoformat(),origin,int(demo)))
        return ident
    def list(self,demo):
        with sqlite3.connect(self.path) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute('SELECT id,name,description,voices,created,origin FROM casts WHERE demo=? ORDER BY created DESC',(int(demo),))]
    def get(self,ident,demo):
        with sqlite3.connect(self.path) as db:
            db.row_factory=sqlite3.Row
            r=db.execute('SELECT * FROM casts WHERE id=? AND demo=?',(ident,int(demo))).fetchone()
        if r is None: raise ValueError('找不到角色')
        return dict(r)
    def export_cast(self, ident, demo):
        """Return a portable ZIP containing only a single cast."""
        row = self.get(ident, demo)
        image = bytes(row['image'])
        manifest = {
            'format': 'xincubian-cast', 'version': 1,
            'name': row['name'], 'description': row['description'],
            'voices': json.loads(row['voices']), 'demo': bool(row['demo']),
            'image_sha256': hashlib.sha256(image).hexdigest(),
        }
        meta = json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')
        _validate_manifest(manifest)
        if len(meta) > MAX_MANIFEST:
            raise ValueError('角色設定超過匯出大小限制')
        _validate_image(image, manifest['image_sha256'])
        buf = BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('manifest.json', meta)
            z.writestr('characters.png', image)
        return buf.getvalue()

    def import_cast(self, package, demo):
        """Validate the whole package before saving; return (id, created)."""
        meta, image = read_cast_package(package)
        if meta['demo'] is not demo:
            raise ValueError('角色包模式不符，請切換至相同製作模式再匯入')
        voices = json.dumps(meta['voices'], ensure_ascii=False, sort_keys=True)
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            for ident, stored_voices, stored_image in db.execute(
                'SELECT id,voices,image FROM casts WHERE demo=? AND name=? AND description=?',
                (int(demo), meta['name'], meta['description'])
            ):
                try:
                    same_voices = json.loads(stored_voices) == meta['voices']
                except (ValueError, TypeError):
                    same_voices = False
                if same_voices and bytes(stored_image) == image:
                    return ident, False
            ident = uuid4().hex
            db.execute('INSERT INTO casts VALUES (?,?,?,?,?,?,?,?)',
                (ident, meta['name'], meta['description'], voices, image,
                 datetime.now(timezone.utc).isoformat(), 'portable-import', int(demo)))
        return ident, True

    def record(self,ident,project):
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT OR IGNORE INTO uses VALUES (?,?,?)',(ident,project,datetime.now(timezone.utc).isoformat()))
    def count(self,ident):
        with sqlite3.connect(self.path) as db: return db.execute('SELECT count(*) FROM uses WHERE id=?',(ident,)).fetchone()[0]

def voice_map(plan):
    voices={}
    saved=plan.get('cast_voices',{})
    for scene in plan['scenes']:
        speaker=scene['speaker']
        if speaker not in voices: voices[speaker]=saved.get(speaker,['coral','onyx','sage','alloy'][len(voices)%4])
    return voices

def import_project(memory,folder,name,demo):
    folder=Path(folder)
    plan=json.loads((folder/'storyboard.json').read_text(encoding='utf-8'))
    if plan.get('demo') is not demo: raise ValueError('作品模式不符')
    return memory.save(name,plan['characters'],voice_map(plan),(folder/'characters.png').read_bytes(),folder.name,demo)


# Portable cast format v1. No filesystem extraction, scripts, databases or
# approval flags are imported.
MAX_IMAGE = 20 * 1024 * 1024
MAX_MANIFEST = 128 * 1024
MAX_PACKAGE = MAX_IMAGE + MAX_MANIFEST + 64 * 1024
ALLOWED_VOICES = {'coral', 'onyx', 'sage', 'alloy'}

def _validate_manifest(meta):
    expected = {'format', 'version', 'name', 'description', 'voices', 'demo', 'image_sha256'}
    if not isinstance(meta, dict) or set(meta) != expected:
        raise ValueError('角色包欄位不正確')
    if meta['format'] != 'xincubian-cast' or type(meta['version']) is not int or meta['version'] != 1:
        raise ValueError('不支援的角色包格式或版本')
    if type(meta['demo']) is not bool:
        raise ValueError('缺少有效的製作模式')
    for key, limit in [('name', 200), ('description', 30000)]:
        value = meta[key]
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError('角色名稱或設定不正確')
    voices = meta['voices']
    if not isinstance(voices, dict) or len(voices) > 100 or any(
        not isinstance(k, str) or not k.strip() or len(k) > 200 or
        not isinstance(v, str) or v not in ALLOWED_VOICES
        for k, v in voices.items()
    ):
        raise ValueError('聲線對應格式不正確')
    digest = meta['image_sha256']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('參考圖驗證碼格式錯誤')

def _validate_image(image, digest):
    if not image or len(image) > MAX_IMAGE or hashlib.sha256(image).hexdigest() != digest:
        raise ValueError('參考圖大小異常或驗證碼不符')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(image)) as im:
                if im.format != 'PNG' or max(im.size) > 4096 or im.width * im.height > 12_000_000 or getattr(im, 'n_frames', 1) != 1:
                    raise ValueError('參考圖須為有效的單張 PNG，且尺寸不超過限制')
                im.verify()
            with Image.open(BytesIO(image)) as im:
                im.load()
    except Exception as exc:
        raise ValueError('參考圖無法安全讀取') from exc

def read_cast_package(package):
    """Return validated manifest and original PNG bytes; never extract files."""
    if not isinstance(package, bytes) or not package or len(package) > MAX_PACKAGE:
        raise ValueError('角色包大小超過限制或內容為空')
    try:
        with zipfile.ZipFile(BytesIO(package)) as z:
            entries = z.infolist()
            if len(entries) != 2 or {i.filename for i in entries} != {'manifest.json', 'characters.png'}:
                raise ValueError('角色包僅能包含 manifest.json 與 characters.png')
            for entry in entries:
                limit = MAX_MANIFEST if entry.filename == 'manifest.json' else MAX_IMAGE
                if not 0 < entry.file_size <= limit or entry.flag_bits & 1:
                    raise ValueError('角色包內檔案大小異常或已加密')
            with z.open('manifest.json') as f:
                raw = f.read(MAX_MANIFEST + 1)
            with z.open('characters.png') as f:
                image = f.read(MAX_IMAGE + 1)
            if len(raw) > MAX_MANIFEST or len(image) > MAX_IMAGE:
                raise ValueError('角色包內容超過限制')
        meta = json.loads(raw.decode('utf-8'))
    except (zipfile.BadZipFile, RuntimeError, UnicodeError, OSError, NotImplementedError, RecursionError) as exc:
        raise ValueError('無法讀取角色 ZIP') from exc
    _validate_manifest(meta)
    _validate_image(image, meta['image_sha256'])
    return meta, image
