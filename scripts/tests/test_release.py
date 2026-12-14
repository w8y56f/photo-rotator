import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('release', Path(__file__).parents[1] / 'release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def test_legacy_notes(self):
        for body in ['versionCode：4。', 'versionCode 3']:
            self.assertEqual(release.remote_info({'assets': [], 'body': body}, '')['versionCode'],
                             4 if '4' in body else 3)

    def test_legacy_apk_fallback(self):
        data = dict(id=1, tag_name='0.9.0', body='', assets=[dict(name='old.apk')])
        with tempfile.TemporaryDirectory() as directory, patch.object(release, 'gh') as gh, \
                patch.object(release, 'sdk_tool', return_value='aapt'), \
                patch.object(release, 'run', return_value="package: versionCode='2'"):
            self.assertEqual(release.remote_info(data, directory)['versionCode'], 2)
            gh.assert_called_once()

    def test_unreadable_history_blocks(self):
        with self.assertRaises(RuntimeError):
            release.remote_info(dict(tag_name='x', assets=[], body=''), '')

    def test_prepare_increment_and_retry(self):
        for local, remote, expected in [(4, 4, 5), (5, 4, 5), (4, 6, 7)]:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                gradle = root / 'gradle'
                gradle.write_text(f'versionName = "1.5.1"\nversionCode = {local}')
                for name in ['README.md', 'README.en.md']:
                    (root / name).write_text('- Version: `1.5.0` (versionCode `4`)')
                with patch.object(release, 'ROOT', root), patch.object(release, 'GRADLE', gradle), \
                     patch.object(release, 'releases', return_value=[{}]), \
                     patch.object(release, 'remote_info', return_value={'versionCode': remote}):
                    release.prepare()
                self.assertIn(f'versionCode = {expected}', gradle.read_text())
                self.assertIn('`1.5.1`', (root / 'README.en.md').read_text())

    def test_history_failure_does_not_edit(self):
        with patch.object(release, 'versions', return_value=('1.5.1', 4)), \
             patch.object(release, 'releases', side_effect=RuntimeError('network')), \
             patch.object(Path, 'write_text') as write:
            with self.assertRaises(RuntimeError):
                release.prepare()
            write.assert_not_called()


    def test_repair_upload_order_and_retry_guards(self):
        import hashlib
        for immutable in (False, True):
            with tempfile.TemporaryDirectory() as directory:
                out = Path(directory)
                apk = out / 'photo-rotator-1.5.1-build.6.apk'
                apk.write_bytes(b'new apk')
                info = dict(versionCode=6, versionName='1.5.1', commit='newcommit',
                            apkName=apk.name, sha256=hashlib.sha256(apk.read_bytes()).hexdigest())
                (out / 'update.json').write_text(json.dumps(info))
                notes = out / 'notes.md'
                notes.write_text('Bug fixes')
                old = dict(id=1, tag_name='1.5.1', draft=False, prerelease=False,
                           immutable=immutable, published_at='2026-01-01',
                           assets=[dict(name='old.apk'), dict(name='update.json')])
                calls = []

                def run(*args):
                    if args[1:3] == ('rev-parse', 'HEAD'): return 'newcommit'
                    if args[1:3] == ('rev-list', '-n'): return 'original-tag-commit'
                    if args[1] == 'ls-remote': return 'original-tag-commit refs/tags/1.5.1^{}'
                    if args[1] == 'branch': return 'origin/main'
                    return ''

                def gh(*args):
                    calls.append(args)
                    if args[:2] == ('release', 'download'):
                        dest = Path(args[args.index('--dir') + 1])
                        filename = args[args.index('--pattern') + 1]
                        (dest / filename).write_bytes(
                            json.dumps(info).encode() if filename == 'update.json' else b'new apk')
                    if args[:2] == ('release', 'view'):
                        return json.dumps(dict(isDraft=False, url='release-url', assets=[
                            dict(name=apk.name), dict(name='update.json'), dict(name='old.apk')]))
                    return ''

                with patch.object(release, 'OUT', out), patch.object(release, 'versions', return_value=('1.5.1', 6)), \
                     patch.object(release, 'releases', return_value=[old]), \
                     patch.object(release, 'remote_info', return_value={'versionCode': 5}), \
                     patch.object(release, 'signature', return_value=['same-certificate']), \
                     patch.object(release, 'run', side_effect=run), patch.object(release, 'gh', side_effect=gh):
                    if immutable:
                        with self.assertRaisesRegex(RuntimeError, 'immutable'):
                            release.publish(notes)
                        self.assertEqual(calls, [])
                    else:
                        release.publish(notes)
                        uploads = [c for c in calls if c[:2] == ('release', 'upload')]
                        self.assertEqual(Path(uploads[0][3]).name, apk.name)
                        self.assertEqual(Path(uploads[1][3]).name, 'update.json')
                        delete = next(i for i, c in enumerate(calls) if c[:2] == ('release', 'delete-asset'))
                        self.assertGreater(delete, max(i for i, c in enumerate(calls) if c[:2] == ('release', 'download')))
                        self.assertFalse(any(c[:2] == ('release', 'create') for c in calls))


if __name__ == '__main__':
    unittest.main()
