"""Holdout isolation guard for learning/retrieval pipelines.

Loads an exclusion manifest (schema tradinglab-holdout-exclusions-v1, kept on
the owner's machine, never committed) that lists salted hashes of held-out
Telegram message ids and sha256 of exam images. Holdout answers and raw ids are
not in the manifest, so the guard can run inside the learning agent without
exposing them.

Usage:
    g = HoldoutGuard.load(os.environ['TRADINGLAB_HOLDOUT_EXCLUSIONS'])
    clean = g.filter_messages(records)          # drops held-out messages
    g.assert_clean(records, images=paths)       # raises on any leak
"""
import hashlib, json
from pathlib import Path

SCHEMA = 'tradinglab-holdout-exclusions-v1'
ID_KEYS = ('id', 'message_id', 'source_message_id', 'reply_to', 'reply_to_message_id', 'first_id')


class HoldoutLeak(ValueError):
    pass


class HoldoutGuard:
    def __init__(self, salt, id_hashes, image_hashes):
        if not salt or not id_hashes:
            raise ValueError('empty exclusion manifest')
        self.salt = salt; self.id_hashes = frozenset(id_hashes); self.image_hashes = frozenset(image_hashes)

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text())
        if d.get('schema') != SCHEMA:
            raise ValueError(f'unexpected schema {d.get("schema")!r}')
        imgs = d.get('excluded_image_sha256', {})
        imgs = [h for v in imgs.values() for h in v] if isinstance(imgs, dict) else imgs
        return cls(d['salt'], d['excluded_message_id_hashes'], imgs)

    def _h(self, i):
        return hashlib.sha256(f'{self.salt}:{int(i)}'.encode()).hexdigest()

    def is_held_out_id(self, i):
        try:
            return self._h(i) in self.id_hashes
        except (TypeError, ValueError):
            return False

    def is_held_out_image(self, data_or_hash):
        h = data_or_hash if isinstance(data_or_hash, str) else hashlib.sha256(data_or_hash).hexdigest()
        return h in self.image_hashes

    def record_ids(self, rec):
        """Every message id referenced by a record, including its reply target."""
        out = set()
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ID_KEYS and isinstance(v, int) and not isinstance(v, bool):
                        out.add(v)
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(rec)
        return out

    def filter_messages(self, records):
        return [r for r in records if not any(self.is_held_out_id(i) for i in self.record_ids(r))]

    def assert_clean(self, records=(), images=()):
        bad = sum(1 for r in records if any(self.is_held_out_id(i) for i in self.record_ids(r)))
        bad_img = sum(1 for p in images if self.is_held_out_image(Path(p).read_bytes()))
        if bad or bad_img:
            # counts only: never echo the held-out ids or content
            raise HoldoutLeak(f'{bad} record(s) and {bad_img} image(s) belong to a holdout set')
