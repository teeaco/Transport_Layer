"""Детерминированная сборка, сохранение состояния и outbox в одной SQLite."""
import json
import sqlite3
import time

from common.models import Manifest, Review, Segment, digest


class Assembly:
    def __init__(self, path: str, idle_cycles: int = 3):
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS messages (key TEXT PRIMARY KEY, manifest TEXT NOT NULL,
            parts TEXT NOT NULL, idle INTEGER NOT NULL DEFAULT 0, changed INTEGER NOT NULL DEFAULT 1,
            result TEXT, delivered INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
        ''')
        self.idle_cycles = idle_cycles

    @staticmethod
    def key(obj):
        return f'{obj.request_id}:{obj.paragraph_number}'

    def accept_manifest(self, manifest: Manifest):
        key = self.key(manifest)
        row = self.db.execute('SELECT manifest FROM messages WHERE key=?', (key,)).fetchone()
        if row and Manifest.model_validate_json(row[0]) != manifest:
            raise ValueError('Конфликт манифестов')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO messages(key,manifest,parts,created) VALUES (?,?,?,?)',
                            (key, manifest.model_dump_json(), '{}', time.time()))

    def accept_segment(self, segment: Segment):
        key = self.key(segment)
        row = self.db.execute('SELECT manifest,parts,result FROM messages WHERE key=?', (key,)).fetchone()
        if not row:
            raise ValueError('Сегмент без манифеста')
        manifest, parts = Manifest.model_validate_json(row[0]), json.loads(row[1])
        if row[2]:
            return
        for name in ('username', 'send_time', 'paragraphs_count', 'total_segments'):
            if getattr(manifest, name) != getattr(segment, name):
                raise ValueError('Метаданные сегмента не совпадают с манифестом')
        index = str(segment.segment_number)
        if index in parts:
            if parts[index] != segment.payload:
                self._finish(key, manifest, '', 'integrity')
            return  # повтор не сбрасывает счётчик ожидания
        parts[index] = segment.payload
        with self.db:
            self.db.execute('UPDATE messages SET parts=?,changed=1,idle=0 WHERE key=?', (json.dumps(parts, ensure_ascii=False), key))

    def _finish(self, key, manifest, comment, error_code=None):
        result = Review(**manifest.model_dump(exclude={'total_segments', 'sha256', 'error'}),
                        comment=comment if error_code is None else '', error=error_code is not None, error_code=error_code)
        with self.db:
            self.db.execute('UPDATE messages SET result=?,parts=? WHERE key=?', (result.model_dump_json(), '{}', key))

    def tick(self):
        for key, raw, part_json, idle, changed in self.db.execute(
                'SELECT key,manifest,parts,idle,changed FROM messages WHERE result IS NULL').fetchall():
            manifest, parts = Manifest.model_validate_json(raw), json.loads(part_json)
            if manifest.error:
                self._finish(key, manifest, '', 'generation')
            elif len(parts) == manifest.total_segments:
                comment = ''.join(parts[str(i)] for i in range(1, manifest.total_segments + 1))
                self._finish(key, manifest, comment, None if digest(comment) == manifest.sha256 else 'integrity')
            else:
                idle = 0 if changed else idle + 1
                if idle >= self.idle_cycles:
                    self._finish(key, manifest, '', 'segment_loss')
                else:
                    with self.db:
                        self.db.execute('UPDATE messages SET idle=?,changed=0 WHERE key=?', (idle, key))

    def pending(self):
        return [(key, json.loads(raw)) for key, raw in self.db.execute(
            'SELECT key,result FROM messages WHERE result IS NOT NULL AND delivered=0').fetchall()]

    def delivered(self, key):
        with self.db:
            self.db.execute('UPDATE messages SET delivered=1 WHERE key=?', (key,))

    def cleanup(self):
        with self.db:
            self.db.execute('DELETE FROM messages WHERE delivered=1 AND created<?', (time.time() - 86400,))

    def close(self):
        self.db.close()
