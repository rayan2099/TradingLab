import hashlib, json, tempfile, unittest
from pathlib import Path
from holdout_guard import HoldoutGuard, HoldoutLeak, SCHEMA

SALT = 'test-salt'
h = lambda i: hashlib.sha256(f'{SALT}:{i}'.encode()).hexdigest()


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); d = Path(self.tmp.name)
        self.img = d / 'exam.png'; self.img.write_bytes(b'synthetic-exam-image'); self.ok_img = d / 'train.png'; self.ok_img.write_bytes(b'train')
        m = {'schema': SCHEMA, 'salt': SALT, 'excluded_message_id_hashes': [h(101), h(202)],
             'excluded_image_sha256': {'B003': [hashlib.sha256(b'synthetic-exam-image').hexdigest()]}}
        (d / 'ex.json').write_text(json.dumps(m)); self.g = HoldoutGuard.load(d / 'ex.json')

    def test_filters_direct_and_reply_links(self):
        recs = [{'id': 1}, {'id': 101}, {'id': 3, 'reply_to': 202}, {'id': 4, 'context': [{'message_id': 202}]}, {'id': 5, 'text': '101'}]
        self.assertEqual([r['id'] for r in self.g.filter_messages(recs)], [1, 5])

    def test_assert_clean_reports_counts_not_ids(self):
        with self.assertRaises(HoldoutLeak) as e:
            self.g.assert_clean([{'id': 101}], images=[self.img])
        self.assertIn('1 record(s) and 1 image(s)', str(e.exception)); self.assertNotIn('101', str(e.exception))
        self.g.assert_clean([{'id': 1}], images=[self.ok_img])

    def test_rejects_bad_manifest(self):
        p = Path(self.tmp.name) / 'bad.json'; p.write_text(json.dumps({'schema': 'other'}))
        with self.assertRaises(ValueError):
            HoldoutGuard.load(p)


if __name__ == '__main__':
    unittest.main()
