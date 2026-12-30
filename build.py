#!/usr/bin/env python3
"""Build Android LWJGL natives from the component manifest."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from scripts.common import ABI, BUILD, MIN_ANDROID_API, ROOT, SOURCES, TEMP, digest, run
from scripts.manifest import components, select_components
from scripts.package import package
from scripts.sources import fetch, source_commit


def executable(name, sdk):
    suffix = '.exe' if os.name == 'nt' else ''
    pinned = sdk / 'cmake/3.22.1/bin' / (name + suffix)
    if pinned.is_file():
        return pinned
    located = shutil.which(name)
    if located:
        return Path(located)
    installations = sorted((sdk / 'cmake').glob('*/bin/' + name + suffix))
    if installations:
        return installations[-1]
    raise RuntimeError(f'{name} not found; install CMake/Ninja or add them to PATH')


def main():
    config = json.loads((ROOT / 'build-manifest.json').read_text(encoding='utf-8'))
    sources = json.loads((ROOT / 'sources.lock.json').read_text(encoding='utf-8'))
    available = components(config, sources)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ndk', default=os.getenv('ANDROID_NDK_HOME') or os.getenv('ANDROID_NDK_ROOT'))
    parser.add_argument('--sdk', default=os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT') or '')
    parser.add_argument('--jobs', type=int, default=min(os.cpu_count() or 2, 8))
    parser.add_argument('--only', action='append', choices=[*config['bindings'], *config['libraries']],
                        help='Build and package only the specified component(s) for a partial build')
    parser.add_argument('--series', choices=sorted({c.series for c in available if c.series}))
    parser.add_argument('--fetch-only', action='store_true')
    parser.add_argument('--offline', action='store_true', help='Use cached source archives without downloading')
    args = parser.parse_args()

    try:
        selected, is_full_build = select_components(available, args.only, args.series)
    except ValueError as error:
        parser.error(str(error))
    fetch(sources, args.offline)
    if args.fetch_only:
        return

    if not args.ndk:
        parser.error('Pass --ndk or set ANDROID_NDK_HOME')
    ndk = Path(args.ndk).resolve()
    toolchain = ndk / 'build/cmake/android.toolchain.cmake'
    if not toolchain.is_file():
        parser.error('Invalid NDK: ' + str(ndk))

    bindings = ';'.join(f'{c.source}:{c.key}:{c.filename}' for c in selected if c.series)
    projects = ';'.join(f'{c.key}:{c.filename}' for c in selected if not c.series)
    metadata = []
    if any(c.source == 'jemalloc' for c in selected):
        jemalloc = sources['jemalloc']
        metadata = [
            f"-DJEMALLOC_VERSION={jemalloc['ref'].removeprefix('v')}",
            f"-DJEMALLOC_COMMIT={source_commit('jemalloc', jemalloc)}",
        ]
    sdk = Path(args.sdk).resolve() if args.sdk else Path()
    cmake = executable('cmake', sdk)
    ninja = executable('ninja', sdk)
    build = BUILD / 'cmake'
    for variable in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[variable] = str(TEMP)

    run([cmake, '-S', ROOT, '-B', build, '-G', 'Ninja',
         f'-DCMAKE_MAKE_PROGRAM={ninja.as_posix()}', f'-DCMAKE_TOOLCHAIN_FILE={toolchain.as_posix()}',
         f'-DSOURCES={SOURCES.as_posix()}',
         f'-DANDROID_ABI={ABI}', f'-DANDROID_PLATFORM=android-{MIN_ANDROID_API}',
         f'-DJNI_TARGETS={bindings}', f'-DNATIVE_PROJECTS={projects}', *metadata,
         '-DANDROID_STL=c++_shared', '-DCMAKE_BUILD_TYPE=Release',
         f'-DPYTHON_EXECUTABLE={Path(sys.executable).as_posix()}',
         f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}',
         f'-DPython_EXECUTABLE={Path(sys.executable).as_posix()}',
         '-DCMAKE_POLICY_VERSION_MINIMUM=3.5'])

    run([cmake, '--build', build, '--parallel', args.jobs, '--target', 'android_natives'])

    install = BUILD / 'install'
    if install.exists():
        shutil.rmtree(install)
    run([cmake, '--install', build, '--prefix', install, '--component', 'android_natives'])

    dependencies = (build / 'license-dependencies.txt').read_text(encoding='utf-8').splitlines()
    output = ROOT / 'dist' if is_full_build else BUILD / 'partial'
    output.mkdir(exist_ok=True)
    (output / 'manifest.json').unlink(missing_ok=True)
    packages = package(ndk, sources, selected, dependencies, install, output, is_full_build)
    (output / 'SHA256SUMS').write_text(
        ''.join(digest(path) + '  ' + path.name + '\n' for path in packages),
        encoding='utf-8', newline='\n',
    )


if __name__ == '__main__':
    main()
