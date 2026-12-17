import hashlib
import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from PIL import Image
from character_memory import CharacterMemory, read_cast_package

def pack(meta, image, extra=None):
    buf = BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('manifest.json', json.dumps(meta, ensure_ascii=False))
        z.writestr('characters.png', image)
        if extra:
            z.writestr(extra, 'not allowed')
    return buf.getvalue()

class CharacterTransferTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = CharacterMemory(self.tmp.name + '/local')
        self.target = CharacterMemory(self.tmp.name + '/cloud')
        buf = BytesIO()
        Image.new('RGB', (48, 72), 'green').save(buf, 'PNG')
        self.ident = self.source.save('阿堯系列', '貓頭鷹與兔子', {'阿堯':'onyx','小兔':'coral'}, buf.getvalue(), 'old-project', True)
        self.source.record(self.ident, 'old-project')
        self.package = self.source.export_cast(self.ident, True)
        self.meta, self.image = read_cast_package(self.package)

    def test_roundtrip(self):
        ident, created = self.target.import_cast(self.package, True)
        self.assertTrue(created)
        original = self.source.get(self.ident, True)
        restored = self.target.get(ident, True)
        for key in ('name','description','image','demo'):
            self.assertEqual(original[key], restored[key])
        self.assertEqual(json.loads(original['voices']), json.loads(restored['voices']))
        self.assertEqual(self.target.count(ident), 0)
        self.assertEqual(self.target.import_cast(self.package, True), (ident, False))
        self.assertEqual(len(self.target.list(True)), 1)
        self.assertEqual(self.source.count(self.ident), 1)

    def test_mode_separation(self):
        with self.assertRaises(ValueError):
            self.target.import_cast(self.package, False)
        with self.assertRaises(ValueError):
            self.source.export_cast(self.ident, False)
        self.assertEqual(self.target.list(False), [])
        self.assertEqual(self.target.list(True), [])

    def test_invalid_packages(self):
        invalid = [
            b'not zip',
            pack(self.meta, self.image, '../evil.py'),
            pack(self.meta, self.image+b'changed'),
            pack(dict(self.meta, version=2), self.image),
            pack(dict(self.meta, voices={'阿堯':'invalid'}), self.image),
            pack(dict(self.meta, demo=1), self.image),
            pack(dict(self.meta, video_reviewed=True), self.image),
        ]
        wrong_image = b'not an image'
        invalid.append(pack(dict(self.meta, image_sha256=hashlib.sha256(wrong_image).hexdigest()), wrong_image))
        for payload in invalid:
            with self.subTest(payload=payload[:30]):
                with self.assertRaises(ValueError):
                    self.target.import_cast(payload, True)
        self.assertEqual(self.target.list(True), [])

    def test_same_name_different_description(self):
        self.target.import_cast(self.package, True)
        ident, created = self.target.import_cast(pack(dict(self.meta, description='不同角色'), self.image), True)
        self.assertTrue(created)
        self.assertEqual(len(self.target.list(True)), 2)

    def test_existing_database_preserved(self):
        restored = CharacterMemory(self.tmp.name + '/local')
        self.assertEqual(restored.import_cast(self.package, True), (self.ident, False))
        self.assertEqual(restored.count(self.ident), 1)

if __name__ == '__main__':
    unittest.main()
