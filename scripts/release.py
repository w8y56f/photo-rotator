#!/usr/bin/env python3
"""Release helper. prepare edits version files; metadata validates APK; publish requires explicit release request."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'w8y56f/photo-rotator'
GRADLE = ROOT / 'app/build.gradle.kts'
OUT = ROOT / 'app/build/outputs/apk/debug'


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def gh(*args):
    return run('gh', *args, '--repo', REPO)


def versions():
    text = GRADLE.read_text()
    return re.search(r'versionName = "([^"]+)"', text)[1], int(re.search(r'versionCode = (\d+)', text)[1])


def releases():
    pages = json.loads(run('gh', 'api', '--paginate', '--slurp', f'repos/{REPO}/releases?per_page=100'))
    return [r for page in pages for r in page]


def remote_info(release, directory):
    if not any(a['name'] == 'update.json' for a in release['assets']):
        # Legacy releases recorded their build number in release notes.
        match = re.search(r'versionCode\D{0,20}(\d+)', release.get('body') or '', re.I)
        if match:
            return {'versionCode': int(match[1])}
        asset = next((a for a in release['assets'] if a['name'].endswith('.apk')), None)
        if not asset:
            raise RuntimeError('Historical release has no metadata or APK: ' + release['tag_name'])
        target = Path(directory) / str(release['id'])
        target.mkdir()
        gh('release', 'download', release['tag_name'], '--pattern', asset['name'], '--dir', str(target))
        badging = run(sdk_tool('aapt'), 'dump', 'badging', str(target / asset['name']))
        return {'versionCode': int(re.search(r"versionCode='(\d+)'", badging)[1])}
    target = Path(directory) / str(release['id'])
    target.mkdir()
    gh('release', 'download', release['tag_name'], '--pattern', 'update.json', '--dir', str(target))
    return json.loads((target / 'update.json').read_text())


def prepare():
    name, code = versions()
    with tempfile.TemporaryDirectory() as directory:
        highest = max([int(remote_info(r, directory)['versionCode']) for r in releases()] + [0])
    next_code = code if code > highest else highest + 1
    GRADLE.write_text(re.sub(r'versionCode = \d+', f'versionCode = {next_code}', GRADLE.read_text()))
    for filename in ('README.md', 'README.en.md'):
        path = ROOT / filename
        text = re.sub(r'versionCode `\d+`', f'versionCode `{next_code}`', path.read_text())
        text = re.sub(r'(- (?:版本|Version)：?\s*|\- Version: )`[^`]+`', lambda m: m[1] + f'`{name}`', text)
        path.write_text(text)
    print(f'Prepared {name}, versionCode {next_code}; commit release changes before building.')


def sdk_tool(tool):
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if not sdk:
        sdk = re.search(r'^sdk.dir=(.+)$', (ROOT / 'local.properties').read_text(), re.M)[1]
    candidates = list((Path(sdk) / 'build-tools').glob('*/' + tool))
    return str(max(candidates, key=lambda p: tuple(int(x) for x in p.parent.name.split('.'))))


def signature(apk):
    output = run(sdk_tool('apksigner'), 'verify', '--print-certs', str(apk))
    return re.findall(r'certificate SHA-256 digest: (\w+)', output)


def metadata():
    if run('git', 'status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('Commit tracked release changes before building')
    name, code = versions()
    apk = OUT / 'app-debug.apk'
    badging = run(sdk_tool('aapt'), 'dump', 'badging', str(apk))
    package = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging)
    if not package or package.groups() != ('dev.stone.photorotator', str(code), name):
        raise RuntimeError('APK version/package does not match Gradle')
    commit = run('git', 'rev-parse', 'HEAD')
    configs = list((ROOT / 'app/build/generated/source/buildConfig/debug').rglob('BuildConfig.java'))
    if len(configs) != 1:
        raise RuntimeError('Missing generated BuildConfig')
    config = configs[0].read_text()
    if f'GIT_COMMIT = "{commit[:7]}"' not in config or 'GIT_DIRTY = false' not in config:
        raise RuntimeError('BuildConfig must match the clean release commit')
    if not signature(apk):
        raise RuntimeError('Missing APK signing certificate')
    target = OUT / f'photo-rotator-{name}-build.{code}.apk'
    target.write_bytes(apk.read_bytes())
    info = dict(versionCode=code, versionName=name,
                minSdk=int(re.search(r"sdkVersion:'(\d+)'", badging)[1]), apkName=target.name,
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(), commit=commit)
    (OUT / 'update.json').write_text(json.dumps(info, indent=2) + '\n')
    print(json.dumps(info, indent=2))


def publish(notes):
    info = json.loads((OUT / 'update.json').read_text())
    name, code = versions()
    apk = OUT / info['apkName']
    if (name, code, run('git', 'rev-parse', 'HEAD')) != (info['versionName'], info['versionCode'], info['commit']):
        raise RuntimeError('Release identity changed')
    if run('git', 'status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('Working tree changed')
    if hashlib.sha256(apk.read_bytes()).hexdigest() != info['sha256']:
        raise RuntimeError('APK digest changed')
    history = releases()
    existing = next((r for r in history if r['tag_name'] == name), None)
    if existing and (existing.get('immutable') or existing['prerelease']):
        raise RuntimeError('Existing release is immutable or is not a published stable release')
    with tempfile.TemporaryDirectory() as directory:
        maximum = 0
        for release in history:
            if release['tag_name'] == name and release['draft']:
                if run('git', 'rev-list', '-n', '1', name) != info['commit']:
                    raise RuntimeError('Draft retry must match original build commit')
                for asset in release['assets']:
                    if asset['name'].endswith('.apk'):
                        if asset['name'] != apk.name:
                            raise RuntimeError('Draft contains another build')
                        retry_dir = Path(directory) / 'draft-retry'
                        retry_dir.mkdir(exist_ok=True)
                        gh('release', 'download', name, '--pattern', apk.name, '--dir', str(retry_dir))
                        if hashlib.sha256((retry_dir / apk.name).read_bytes()).hexdigest() != info['sha256']:
                            raise RuntimeError('Draft APK differs from retry artifact')
                continue
            old = remote_info(release, directory)
            maximum = max(maximum, int(old['versionCode']))
            if int(old['versionCode']) == code:
                if release['tag_name'] != name or old.get('sha256') != info['sha256'] or old.get('commit') != info['commit']:
                    raise RuntimeError('Build number already belongs to another artifact')
        if maximum > code:
            raise RuntimeError('A newer build already exists')
        # Validate against the newest prior APK, including legacy releases.
        prior = sorted([r for r in history if not r['draft']], key=lambda r: r['published_at'] or '', reverse=True)
        previous = next((r for r in prior if any(a['name'].endswith('.apk') for a in r['assets'])), None)
        if previous:
            asset = next(a for a in previous['assets'] if a['name'].endswith('.apk'))
            gh('release', 'download', previous['tag_name'], '--pattern', asset['name'], '--dir', directory)
            if signature(Path(directory) / asset['name']) != signature(apk):
                raise RuntimeError('Signing certificate differs from previous release')
    tag_commit = run('git', 'rev-list', '-n', '1', name)
    if not tag_commit:
        raise RuntimeError('Create and push the release tag first')
    if not existing and tag_commit != info['commit']:
        raise RuntimeError('New release tag must match build commit')
    remote_tag = run('git', 'ls-remote', 'origin', 'refs/tags/' + name, 'refs/tags/' + name + '^{}')
    remote_lines = remote_tag.splitlines()
    if not remote_lines or remote_lines[-1].split()[0] != tag_commit:
        raise RuntimeError('Remote tag does not match local tag')
    run('git', 'fetch', 'origin', '--quiet')
    if not run('git', 'branch', '-r', '--contains', info['commit']):
        raise RuntimeError('Build commit is not on a remote branch')
    body = Path(notes).read_text() + '\n\n' + (
        f"versionCode: {code}\nBuild commit: {info['commit']}\nSHA-256: {info['sha256']}\n"
        'Signing: Android debug key (not production signing).\n'
        'For repair builds, the original tag continues to identify the initial release.\n')
    notes_file = OUT / 'release-notes.md'
    notes_file.write_text(body)
    if not existing:
        gh('release', 'create', name, '--verify-tag', '--draft', '--title', f'Photo Rotator {name}', '--notes-file', str(notes_file))
    gh('release', 'upload', name, str(apk), '--clobber')
    gh('release', 'upload', name, str(OUT / 'update.json'), '--clobber')
    gh('release', 'edit', name, '--draft=false', '--latest', '--notes-file', str(notes_file))
    current = json.loads(gh('release', 'view', name, '--json', 'assets,isDraft,url'))
    if current['isDraft'] or not {apk.name, 'update.json'} <= {a['name'] for a in current['assets']}:
        raise RuntimeError('Published assets missing')
    with tempfile.TemporaryDirectory() as directory:
        gh('release', 'download', name, '--pattern', 'update.json', '--dir', directory)
        if json.loads((Path(directory) / 'update.json').read_text()) != info:
            raise RuntimeError('Remote metadata differs')
        gh('release', 'download', name, '--pattern', apk.name, '--dir', directory)
        if hashlib.sha256((Path(directory) / apk.name).read_bytes()).hexdigest() != info['sha256']:
            raise RuntimeError('Remote APK digest differs')
    for asset in current['assets']:
        if asset['name'].endswith('.apk') and asset['name'] != apk.name:
            gh('release', 'delete-asset', name, asset['name'], '--yes')
    print(current['url'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'metadata', 'publish'])
    parser.add_argument('--notes', type=Path)
    args = parser.parse_args()
    if args.action == 'prepare': prepare()
    elif args.action == 'metadata': metadata()
    elif args.notes: publish(args.notes)
    else: parser.error('publish requires --notes')
