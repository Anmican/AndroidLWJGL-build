import os
import platform
import re
import shutil
import subprocess
import zipfile

from .common import ROOT, SOURCES, run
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


def license_files(name, source_names, selected):
    source = SOURCES / name
    if name == 'freetype':
        # LICENSE.TXT describes the choices. The FreeType License itself is here.
        yield source / 'docs/FTL.TXT'

    modules = set()
    if selected and name.startswith('lwjgl'):
        modules = {c.key for c in selected if c.source == name} | {'core'}
        if 'vma' in modules:
            modules.add('vulkan')

    for path in source.rglob('*'):
        filename = path.name.lower()
        if not any(word in filename for word in ('license', 'copying', 'notice', 'copyright')):
            continue
        if filename.endswith(('.cfg', '.py', '.xml')) or filename.startswith(('no-copyright', 'update-copyright')):
            continue
        if not path.is_file():
            continue
        parts = path.relative_to(source).parts
        if modules and len(parts) > 1:
            if len(parts) < 4 or parts[0] != 'modules' or parts[2] not in modules:
                continue
        # Older caches may contain duplicate dependency trees under shaderc.
        if name == 'shaderc' and len(parts) > 2 and parts[0] == 'third_party' and parts[1] in source_names:
            continue
        yield path


def add_licenses(archive, source_names, selected=None):
    seen = {}
    aliases = []
    for name in sorted(source_names):
        for path in sorted(license_files(name, source_names, selected), key=lambda p: p.as_posix()):
            target = 'licenses/' + path.relative_to(SOURCES).as_posix()
            if selected:
                # Compare text without whitespace differences, but ship the original bytes.
                content = b' '.join(path.read_bytes().removeprefix(b'\xef\xbb\xbf').split())
                if content in seen:
                    aliases.append(f'{target} -> {seen[content]}')
                    continue
                seen[content] = target
            add_file(archive, path, target)
    if aliases:
        archive.writestr(zipfile.ZipInfo('licenses/aliases.txt', (1980, 1, 1, 0, 0, 0)),
                         '\n'.join(aliases) + '\n', compress_type=zipfile.ZIP_DEFLATED)


def package(ndk, sources, selected, dependencies, install, output, package_sources):
    host = 'windows-x86_64' if os.name == 'nt' else ('darwin-x86_64' if platform.system() == 'Darwin' else 'linux-x86_64')
    tools = ndk / 'toolchains/llvm/prebuilt' / host / 'bin'
    suffix = '.exe' if os.name == 'nt' else ''
    readelf = tools / ('llvm-readelf' + suffix)
    allowed = SYSTEM_LIBRARIES | {c.filename for c in selected}
    strip = tools / ('llvm-strip' + suffix)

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

    runtime_package = output / 'lwjgl-android-arm64.zip'
    with zipfile.ZipFile(runtime_package, 'w') as archive:
        for component in selected:
            add_file(archive, install / component.installed_path, component.package_path.as_posix())
        add_licenses(archive, license_sources, selected)
    print('Package:', runtime_package, flush=True)

    packages = [runtime_package]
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
