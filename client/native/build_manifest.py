"""Collect native release binaries with pinned source and patch provenance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE_COMMIT = 'dd5641492a71e966b96b8a91398b44bb3df67d88'
PATCH = Path(__file__).resolve().parents[1] / 'patches/otclient-4.1-autowalk.patch'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_patch_chain(source, revision, patches):
    """The patched files must be exactly the pinned revision plus every patch, applied in order.

    A reverse check per patch stops holding once a later patch edits the lines of an earlier one
    (security-web-edge rewrites parts of security-tls), so the chain is replayed on a scratch index.
    """
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'))
        subprocess.run(['git', 'read-tree', revision], cwd=source, env=env, check=True)
        for patch in patches:
            subprocess.run(['git', 'apply', '--cached', str(patch)], cwd=source, env=env, check=True)
        touched = sorted({line.split('\t')[2] for patch in patches for line in subprocess.run(
            ['git', 'apply', '--numstat', str(patch)], cwd=source, check=True, capture_output=True, text=True).stdout.splitlines()})
        changed = subprocess.run(['git', 'diff', '--name-only', '--'] + touched, cwd=source, env=env, check=True,
                                 capture_output=True, text=True).stdout.split()
        if changed:
            raise SystemExit('Delivered source differs from the patched revision: ' + ', '.join(changed))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--platform', choices=['windows', 'linux'], required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    revision = subprocess.check_output(['git', '-C', str(args.source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != SOURCE_COMMIT:
        raise SystemExit('Unexpected OTClient source revision')
    # Game fixes applied after autowalk (the name flicker of #194, latin1 keyboard input on
    # macOS of #390, the name offset of big outfits of #441, the big critical hit number of
    # #458, the crash when quitting with the voice connected of #851); recorded by hash.
    game_patches = [PATCH.parent / name for name in ('otclient-4.1-name-flicker.patch', 'otclient-4.1-latin1-input.patch',
                                                     'otclient-4.1-name-offset.patch', 'otclient-4.1-critical-text.patch',
                                                     'otclient-4.1-websocket-exit.patch')]
    tls_patches = [PATCH.parent / name for name in ('security-tls.patch', 'security-tls-probe.patch', 'security-tls-profile.patch',
                                                    'security-web-edge.patch', 'security-lan-edge.patch')]
    # Replaying the chain proves the delivered source is the pinned revision with every patch.
    verify_patch_chain(args.source.resolve(), SOURCE_COMMIT, [PATCH] + game_patches + tls_patches)
    test_path = Path('tls-transport-result.json')
    transport = json.loads(test_path.read_text())
    if not transport.get('passed'):
        raise SystemExit('Native TLS checks must pass before collecting a binary')
    name = 'otclient.exe' if args.platform == 'windows' else 'otclient'
    source = args.source / 'build' / (args.platform + '-release') / 'bin' / name
    args.output.mkdir(parents=True, exist_ok=True)
    binary = args.output / name
    shutil.copy2(source, binary)
    if transport['binary_sha256'] != digest(binary):
        raise SystemExit('TLS tests used a different executable')
    shutil.copy2(test_path, args.output / test_path.name)
    profile_test = json.loads(Path('profile-tls-result.json').read_text())
    if not profile_test.get('passed') or not profile_test.get('profile_mode') or profile_test['binary_sha256'] != digest(binary):
        raise SystemExit('Native profile TLS checks must pass on the same binary')
    shutil.copy2('profile-tls-result.json', args.output / 'profile-tls-result.json')
    manifest = dict(tls_patches={p.name: digest(p) for p in tls_patches}, game_patches={p.name: digest(p) for p in game_patches}, purpose='TLS rehearsal; not public release', platform=args.platform, source=revision, patch_sha256=digest(PATCH),
                    binary=name, sha256=digest(binary))
    statuses=list((args.source/'build'/(args.platform+'-release')).rglob('vcpkg/status'))
    if len(statuses)!=1: raise SystemExit('Expected one installed dependency status file')
    dependencies=[]
    for block in statuses[0].read_text().split('\n\n'):
        record=dict(line.split(': ',1) for line in block.splitlines() if ': ' in line)
        if 'Package' in record and not record.get('Feature'):
            dependencies.append({'name':record['Package'],'version':record.get('Version'),'architecture':record.get('Architecture')})
    if not any(d['name']=='openssl' and d['version']=='3.6.4' for d in dependencies):
        raise SystemExit('OpenSSL security update is missing')
    manifest['openssl_overlay']='960d40ee7351cca3fc648e9d38993b59f01dfd2b'
    manifest['dependencies']=dependencies
    (args.output / 'native-build.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))

if __name__ == '__main__':
    main()
