import re
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from .common import CACHE, ROOT, SOURCES, TEMP, digest, run


def safe_ref_name(ref):
    return re.sub(r'[^A-Za-z0-9._-]+', '_', ref)


def source_archive_path(name, item):
    if item['repo'] == 'LWJGL/lwjgl3':
        name = 'lwjgl'
    version = item.get('version', item['ref'].removeprefix('v'))
    return CACHE / f'{name}-{safe_ref_name(version)}.tar.gz'


def source_commit(name, item):
    # GitHub records the resolved commit in the tar archive's global PAX header.
    with tarfile.open(source_archive_path(name, item)) as archive:
        commit = archive.pax_headers.get('comment', '')
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError(f'Missing or invalid commit in source archive: {name}')
    return commit


def apply_patches(source, patches):
    if not patches:
        return
    # Keep Git from resolving patch paths relative to the parent repository.
    run(['git', 'init', '-q'], cwd=source)
    for patch in patches:
        run(['git', 'apply', '--check', patch], cwd=source)
        run(['git', 'apply', patch], cwd=source)


def fetch(sources, offline=False):
    for directory in (CACHE, SOURCES, TEMP):
        directory.mkdir(parents=True, exist_ok=True)
    for name, item in sources.items():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]*', name):
            raise ValueError(f'Invalid source directory: {name}')
        archive = source_archive_path(name, item)
        if not archive.exists() or digest(archive) != item['sha256']:
            if offline:
                raise RuntimeError(f'Missing or corrupt source archive: {archive}')
            temporary = TEMP / (archive.name + '.download')
            url = f"https://codeload.github.com/{item['repo']}/tar.gz/{item['ref']}"
            print('Downloading', name, item['ref'], flush=True)
            # urllib honors HTTPS_PROXY and the Windows system proxy.
            with urllib.request.urlopen(url, timeout=180) as response, temporary.open('wb') as out:
                shutil.copyfileobj(response, out)
            if digest(temporary) != item['sha256']:
                raise RuntimeError('SHA-256 mismatch: ' + name)
            temporary.replace(archive)
        destination = SOURCES / name
        marker = destination / '.source-ref'
        expected_marker = f"{item['ref']}\n{item['sha256']}\n"
        patches = [ROOT / 'patches' / path for path in item.get('patches', [])]
        expected_marker += ''.join(f'{digest(patch)}\n' for patch in patches)
        if marker.exists() and marker.read_text(encoding='utf-8') == expected_marker:
            if all(subprocess.run(['git', 'apply', '--reverse', '--check', patch],
                                  cwd=destination).returncode == 0 for patch in patches):
                continue
        with TemporaryDirectory(dir=TEMP) as staging:
            with tarfile.open(archive) as source:
                source.extractall(staging, filter='data')
            children = list(Path(staging).iterdir())
            if len(children) != 1 or not children[0].is_dir():
                raise RuntimeError('Unexpected archive layout: ' + name)
            apply_patches(children[0], patches)
            if destination.exists():
                if destination.resolve().parent != SOURCES.resolve():
                    raise RuntimeError(f'Invalid source directory: {destination}')
                shutil.rmtree(destination)
            children[0].rename(destination)
            marker.write_text(expected_marker, encoding='utf-8')
