"""Local persistent cast presets; no API calls."""
import sqlite3, json, hashlib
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
