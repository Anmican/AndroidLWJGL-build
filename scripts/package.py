import json
import os
import platform
import re
import shutil
import subprocess
import zipfile

from .common import ABI, MIN_ANDROID_API, ROOT, SOURCES, digest, run
from .sources import source_archive_path

SYSTEM_LIBRARIES = {
    'libc.so', 'libm.so', 'libdl.so', 'liblog.so', 'libandroid.so',
    'libOpenSLES.so', 'libaaudio.so', 'libc++_shared.so',
}


def add_file(archive, path, name):
    # ZIP entries must not depend on checkout or build timestamps.
    entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    with path.open('rb') as source, archive.open(entry, 'w') as target:
        shutil.copyfileobj(source, target)


def add_licenses(archive, source_names):
    for name in sorted(source_names):
        source = SOURCES / name
        for path in sorted(source.rglob('*')):
            if not path.is_file() or not any(word in path.name.lower() for word in ('license', 'copying', 'notice', 'copyright')):
                continue
            relative = path.relative_to(source)
            # Older caches may still contain duplicate dependency trees under shaderc.
            if name == 'shaderc' and relative.parts[0] == 'third_party' and len(relative.parts) > 2 and relative.parts[1] in source_names:
                continue
            add_file(archive, path, f'licenses/{name}/{relative.as_posix()}')


def package(ndk, sources, selected, dependencies, install, output, package_sources):
    host = 'windows-x86_64' if os.name == 'nt' else ('darwin-x86_64' if platform.system() == 'Darwin' else 'linux-x86_64')
    tools = ndk / 'toolchains/llvm/prebuilt' / host / 'bin'
    suffix = '.exe' if os.name == 'nt' else ''
    readelf = tools / ('llvm-readelf' + suffix)
    allowed = SYSTEM_LIBRARIES | {c.filename for c in selected}
    strip = tools / ('llvm-strip' + suffix)

    libraries = []
    license_sources = {c.source for c in selected} | set(dependencies)

    for component in selected:
        name = component.filename
        file = install / component.installed_path
        if not file.is_file():
            raise RuntimeError('Missing build output: ' + name)
        run([strip, '--strip-unneeded', file])
        elf = subprocess.check_output([str(readelf), '-h', '-d', '-l', str(file)], text=True)
        if 'AArch64' not in elf:
            raise RuntimeError('Incorrect ELF architecture: ' + name)
        needed = re.findall(r'\(NEEDED\).*\[(.*?)\]', elf)
        if set(needed) - allowed:
            raise RuntimeError(f'{name}: unexpected dependencies {set(needed) - allowed}')
        for line in elf.splitlines():
            if line.strip().startswith('LOAD') and int(line.split()[-1], 16) < 16384:
                raise RuntimeError('ELF segment alignment below 16 KiB: ' + name)

        entry = {
            'name': f"{component.name} {component.version}",
            'artifact': component.artifact,
            'version': component.version,
            'path': component.package_path.as_posix(),
            'compatibleVersions': list(component.compatible),
            'size': file.stat().st_size,
            'sha256': digest(file),
        }
        libraries.append(entry)

    manifest = {
        'schemaVersion': 2,
        'abi': ABI,
        'minAndroidApi': MIN_ANDROID_API,
        'libraries': libraries,
    }
    manifest_path = output / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8', newline='\n')

    runtime_package = output / 'lwjgl-android-arm64.zip'
    with zipfile.ZipFile(runtime_package, 'w') as archive:
        add_file(archive, manifest_path, 'manifest.json')
        for component, entry in zip(selected, libraries, strict=True):
            add_file(archive, install / component.installed_path, entry['path'])
        add_licenses(archive, license_sources)
    print('Package:', runtime_package, flush=True)

    packages = [runtime_package, manifest_path]
    if package_sources:
        sources_package = output / 'lwjgl-sources.zip'
        with zipfile.ZipFile(sources_package, 'w') as archive:
            for name, item in sources.items():
                src_tar = source_archive_path(name, item)
                add_file(archive, src_tar, 'sources/' + src_tar.name)
            add_licenses(archive, sources)
            for recipe_file in ('build.py', 'CMakeLists.txt', 'build-manifest.json', 'sources.lock.json', 'LICENSE', 'README.md', 'THIRD-PARTY.md'):
                add_file(archive, ROOT / recipe_file, 'build-recipe/' + recipe_file)
            for script in sorted((ROOT / 'scripts').glob('*.py')):
                add_file(archive, script, 'build-recipe/' + script.relative_to(ROOT).as_posix())
            for patch in sorted((ROOT / 'patches').rglob('*.patch')):
                add_file(archive, patch, 'build-recipe/' + patch.relative_to(ROOT).as_posix())
            for cmake_file in sorted((ROOT / 'cmake').rglob('*')):
                if cmake_file.is_file():
                    add_file(archive, cmake_file, 'build-recipe/' + cmake_file.relative_to(ROOT).as_posix())
            add_file(archive, ROOT / 'README.md', 'README.md')
            add_file(archive, ROOT / 'THIRD-PARTY.md', 'THIRD-PARTY.md')
        print('Sources package:', sources_package, flush=True)
        packages.append(sources_package)

    return packages
