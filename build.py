#!/usr/bin/env python3
"""Fetch configured sources, cross-compile, audit and package Android LWJGL natives."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / '.cache'
SOURCES = CACHE / 'sources'

ABI = 'arm64-v8a'
MIN_ANDROID_API = 29

LIBRARY_SPECS = {
    'lwjgl': {
        'filename': 'liblwjgl.so',
        'artifact': 'org.lwjgl:lwjgl',
        'target': 'lwjgl',
        'name': 'LWJGL Core',
        'licenses': ('lwjgl', 'libffi'),
    },
    'opengl': {
        'filename': 'liblwjgl_opengl.so',
        'artifact': 'org.lwjgl:lwjgl-opengl',
        'target': 'lwjgl_opengl',
        'name': 'LWJGL OpenGL',
        'licenses': ('lwjgl',),
    },
    'stb': {
        'filename': 'liblwjgl_stb.so',
        'artifact': 'org.lwjgl:lwjgl-stb',
        'target': 'lwjgl_stb',
        'name': 'LWJGL STB',
        'licenses': ('lwjgl',),
    },
    'vma': {
        'filename': 'liblwjgl_vma.so',
        'artifact': 'org.lwjgl:lwjgl-vma',
        'target': 'lwjgl_vma',
        'name': 'LWJGL VMA',
        'licenses': ('lwjgl',),
    },
    'freetype': {
        'filename': 'libfreetype.so',
        'artifact': 'org.lwjgl:lwjgl-freetype',
        'target': 'freetype',
        'name': ('FreeType', 'freetype'),
        'licenses': ('freetype',),
    },
    'openal': {
        'filename': 'libopenal.so',
        'artifact': 'org.lwjgl:lwjgl-openal',
        'target': 'OpenAL',
        'name': ('OpenAL Soft', 'openal'),
        'licenses': ('openal',),
    },
    'shaderc': {
        'filename': 'libshaderc.so',
        'artifact': 'org.lwjgl:lwjgl-shaderc',
        'target': 'shaderc_shared',
        'name': ('shaderc', 'shaderc'),
        'licenses': ('shaderc', 'glslang', 'spirv-tools', 'spirv-headers'),
    },
    'spvc': {
        'filename': 'libspirv-cross-c-shared.so',
        'artifact': 'org.lwjgl:lwjgl-spvc',
        'target': 'spirv-cross-c-shared',
        'name': ('SPIRV-Cross', 'spvc'),
        'licenses': ('spvc',),
    },
}

PLATFORM_EXCLUDED_JNI_EXPORTS = {
    'liblwjgl_vma.so': {
        'Java_org_lwjgl_util_vma_Vma_nvmaGetMemoryWin32Handle',
        'Java_org_lwjgl_util_vma_Vma_nvmaGetMemoryWin32Handle2',
    },
}

EXPORTS = {
    'liblwjgl.so': [
        'JNI_OnLoad',
        'Java_org_lwjgl_system_MemoryUtil_ngetPageSize',
    ],
    'liblwjgl_opengl.so': [
        'Java_org_lwjgl_opengl_GL11_glClearAccum',
    ],
    'liblwjgl_stb.so': [
        'Java_org_lwjgl_stb_STBImage_nstbi_1load_1from_1memory__JIJJJI',
    ],
    'liblwjgl_vma.so': [
        'Java_org_lwjgl_util_vma_Vma_nvmaCreateAllocator',
    ],
    'libfreetype.so': [
        'FT_Init_FreeType',
        'FT_New_Memory_Face',
    ],
    'libopenal.so': [
        'alcOpenDevice',
        'alGenSources',
    ],
    'libshaderc.so': [
        'shaderc_compiler_initialize',
        'shaderc_compile_into_spv',
    ],
    'libspirv-cross-c-shared.so': [
        'spvc_context_create',
        'spvc_context_create_compiler',
    ],
}

ALLOWED_NEEDED = {
    'libc.so', 'libm.so', 'libdl.so', 'liblog.so', 'libandroid.so',
    'libOpenSLES.so', 'libaaudio.so', 'libc++_shared.so',
} | {spec['filename'] for spec in LIBRARY_SPECS.values()}

SHA256_RE = re.compile(r'^[a-f0-9]{64}$')


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_ref_name(ref):
    return re.sub(r'[^A-Za-z0-9._-]+', '_', ref)


def source_archive_path(name, item):
    return CACHE / f"{name}-{safe_ref_name(item['ref'])}.tar.gz"


def remove_cached_tree(path):
    resolved = path.resolve()
    if resolved == CACHE.resolve() or not resolved.is_relative_to(CACHE.resolve()):
        raise RuntimeError('Refusing to remove path outside source cache: ' + str(path))
    shutil.rmtree(path)


def fetch(config):
    SOURCES.mkdir(parents=True, exist_ok=True)
    for name, item in config['sources'].items():
        archive = source_archive_path(name, item)
        if not archive.exists() or digest(archive) != item['sha256']:
            temporary = archive.with_suffix('.download')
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
        if marker.exists() and marker.read_text(encoding='utf-8') == expected_marker:
            continue
        if destination.exists():
            remove_cached_tree(destination)
        staging = CACHE / ('extract-' + name)
        if staging.exists():
            remove_cached_tree(staging)
        staging.mkdir()
        with tarfile.open(archive) as source:
            source.extractall(staging, filter='data')
        children = list(staging.iterdir())
        if len(children) != 1 or not children[0].is_dir():
            raise RuntimeError('Unexpected archive layout: ' + name)
        children[0].rename(destination)
        staging.rmdir()
        marker.write_text(expected_marker, encoding='utf-8')
    sync_shaderc_third_party()


def verify_offline_sources(config):
    for name, item in config['sources'].items():
        marker = SOURCES / name / '.source-ref'
        expected = f"{item['ref']}\n{item['sha256']}\n"
        if not marker.is_file() or marker.read_text(encoding='utf-8') != expected:
            raise RuntimeError('Source cache does not match build-manifest.json: ' + name)


def sync_shaderc_third_party():
    # shaderc expects its fixed DEPS sources at these paths; never runs git-sync-deps.
    shader_third_party = SOURCES / 'shaderc' / 'third_party'
    for name in ('glslang', 'spirv-tools', 'spirv-headers'):
        target = shader_third_party / name
        if target.exists():
            if target.is_symlink():
                target.unlink()
            else:
                remove_cached_tree(target)
        shutil.copytree(SOURCES / name, target, ignore=shutil.ignore_patterns('.source-ref'))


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


def patch_sources():
    for patch in json.loads((ROOT / 'patches.json').read_text(encoding='utf-8')):
        path = SOURCES / patch['file']
        content = path.read_text(encoding='utf-8')
        if patch['before'] in content:
            if content.count(patch['before']) != 1:
                raise RuntimeError('Ambiguous patch: ' + patch['file'])
            path.write_text(content.replace(patch['before'], patch['after']), encoding='utf-8')
            print('Applied:', patch['reason'], flush=True)
        elif patch['after'] not in content:
            raise RuntimeError('Source patch does not match: ' + patch['file'])


def shaderc_required_exports():
    source_root = SOURCES / 'lwjgl/modules/lwjgl/shaderc/src/generated/java/org/lwjgl/util/shaderc'
    required = set()
    for name in ('Shaderc.java', 'SPV.java', 'SPVOptimizer.java'):
        source = (source_root / name).read_text(encoding='utf-8')
        symbols = re.findall(r'\bapiGetFunctionAddress\(\s*\w+\s*,\s*"(\w+)"\s*\)', source)
        if not symbols:
            raise RuntimeError(f'{name}: no required native function lookups found')
        required.update(symbols)
    return required


def resolve_display_name(spec, config):
    name_spec = spec['name']
    if isinstance(name_spec, str):
        return f"{name_spec} {config['lwjgl']['version']}"
    label, source_key = name_spec
    source_version = config['sources'][source_key].get('version')
    if not source_version:
        raise RuntimeError(f'Missing version for source {source_key} in build-manifest.json')
    return f'{label} {source_version}'


def resolve_replaces(override):
    replaces = override.get('replaces')
    if replaces is None:
        return None
    if not isinstance(replaces, dict):
        raise RuntimeError('replaces must be an object')
    hashes = replaces.get('sha256')
    reason = replaces.get('reason')
    if not isinstance(hashes, list) or not hashes or not all(isinstance(h, str) and SHA256_RE.match(h) for h in hashes):
        raise RuntimeError('replaces.sha256 must be a non-empty list of lowercase 64-char SHA-256 hex digests')
    if not isinstance(reason, str) or not reason.strip():
        raise RuntimeError('replaces.reason must be a non-empty string')
    return {'sha256': hashes, 'reason': reason}


def collect_licenses(dist_licenses, ndk, source_names, include_ndk_notices):
    dist_licenses.mkdir(parents=True, exist_ok=True)
    if include_ndk_notices:
        for notice in ('NOTICE', 'NOTICE.toolchain'):
            ndk_notice = ndk / notice
            if ndk_notice.is_file():
                shutil.copy2(ndk_notice, dist_licenses / ('Android-NDK-' + notice))
    for name in source_names:
        source = SOURCES / name
        for path in source.rglob('*'):
            if not path.is_file() or not any(word in path.name.lower() for word in ('license', 'copying', 'notice', 'copyright')):
                continue
            relative = path.relative_to(source)
            # Dependencies copied into shaderc have their own entries in sources.
            if name == 'shaderc' and relative.parts[0] == 'third_party' and len(relative.parts) > 2 and relative.parts[1] in ('glslang', 'spirv-tools', 'spirv-headers'):
                continue
            target = dist_licenses / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def audit_and_package(ndk, config, selected_keys, package_sources):
    dist = ROOT / 'dist'
    output = dist / ABI
    host = 'windows-x86_64' if os.name == 'nt' else ('darwin-x86_64' if platform.system() == 'Darwin' else 'linux-x86_64')
    tools = ndk / 'toolchains/llvm/prebuilt' / host / 'bin'
    suffix = '.exe' if os.name == 'nt' else ''
    readelf = tools / ('llvm-readelf' + suffix)
    nm = tools / ('llvm-nm' + suffix)
    strip = tools / ('llvm-strip' + suffix)

    lwjgl_version = config['lwjgl']['version']
    default_compatible = config['lwjgl']['compatibleVersions']
    overrides = config.get('overrides', {})
    known_artifacts = {spec['artifact'] for spec in LIBRARY_SPECS.values()}
    unknown_overrides = set(overrides.keys()) - known_artifacts
    if unknown_overrides:
        raise RuntimeError(f'Unknown override artifact(s): {sorted(unknown_overrides)}')

    libraries = []
    needs_libcxx = False
    license_sources = []

    for key in selected_keys:
        spec = LIBRARY_SPECS[key]
        name = spec['filename']
        file = output / name
        if not file.is_file():
            raise RuntimeError('Missing build output: ' + name)
        run([strip, '--strip-unneeded', file])
        elf = subprocess.check_output([str(readelf), '-h', '-d', '-l', str(file)], text=True)
        if 'AArch64' not in elf:
            raise RuntimeError('Incorrect ELF architecture: ' + name)
        needed = re.findall(r'\(NEEDED\).*\[(.*?)\]', elf)
        if set(needed) - ALLOWED_NEEDED:
            raise RuntimeError(f'{name}: unexpected dependencies {set(needed) - ALLOWED_NEEDED}')
        for line in elf.splitlines():
            if line.strip().startswith('LOAD') and int(line.split()[-1], 16) < 16384:
                raise RuntimeError('ELF segment alignment below 16 KiB: ' + name)
        if 'libc++_shared.so' in needed:
            needs_libcxx = True

        exports = subprocess.check_output([str(nm), '-D', '--defined-only', str(file)], text=True)
        exported = set(line.split()[-1] for line in exports.splitlines() if line.strip())
        expected = EXPORTS[name]
        if name == 'libshaderc.so':
            expected = sorted(set(expected) | shaderc_required_exports())
        missing = sorted(set(expected) - exported)
        if missing:
            raise RuntimeError(f'{name}: missing exports {missing}')

        jni_modules = {
            'liblwjgl.so': 'core',
            'liblwjgl_opengl.so': 'opengl',
            'liblwjgl_stb.so': 'stb',
            'liblwjgl_vma.so': 'vma',
        }
        if name in jni_modules:
            module = jni_modules[name]
            source_root = SOURCES / 'lwjgl/modules/lwjgl' / module / 'src'
            source_files = list((source_root / 'generated/c').glob('*.c')) + list((source_root / 'generated/c').glob('*.cpp'))
            if module == 'core':
                source_files += list((source_root / 'main/c').glob('*.c'))
                source_files += list((source_root / 'generated/c/linux').glob('*.c'))
            declared = set()
            for source in source_files:
                if source.name.startswith('org_lwjgl_opengl_WGL'):
                    continue
                declared.update(re.findall(r'\bJNIEXPORT\s+\w+\s+JNICALL\s+(Java_\w+)\s*\(', source.read_text(encoding='utf-8')))
            declared.difference_update(PLATFORM_EXCLUDED_JNI_EXPORTS.get(name, set()))
            if declared - exported:
                raise RuntimeError(f'{name}: missing generated JNI exports {sorted(declared - exported)}')

        artifact = spec['artifact']
        override = overrides.get(artifact, {})
        compatible_versions = override.get('compatibleVersions', default_compatible)
        if not isinstance(compatible_versions, list) or not compatible_versions:
            raise RuntimeError(f'Invalid compatibleVersions for {artifact}')
        entry = {
            'name': resolve_display_name(spec, config),
            'artifact': artifact,
            'path': f'{ABI}/{name}',
            'compatibleVersions': compatible_versions,
            'size': file.stat().st_size,
            'sha256': digest(file),
            'group': {
                'name': 'LWJGL',
                'version': lwjgl_version,
            },
        }
        replaces = resolve_replaces(override)
        if replaces is not None:
            entry['replaces'] = replaces
        libraries.append(entry)

        for src in spec['licenses']:
            if src not in license_sources:
                license_sources.append(src)

    packaged_so_files = [output / LIBRARY_SPECS[key]['filename'] for key in selected_keys]
    if needs_libcxx:
        runtime = tools.parent / 'sysroot/usr/lib/aarch64-linux-android/libc++_shared.so'
        runtime_output = output / runtime.name
        shutil.copy2(runtime, runtime_output)
        run([strip, '--strip-unneeded', runtime_output])
        runtime_elf = subprocess.check_output([str(readelf), '-h', '-d', '-l', str(runtime_output)], text=True)
        if 'AArch64' not in runtime_elf:
            raise RuntimeError('Incorrect libc++ architecture')
        for line in runtime_elf.splitlines():
            if line.strip().startswith('LOAD') and int(line.split()[-1], 16) < 16384:
                raise RuntimeError('libc++ segment alignment below 16 KiB')
        packaged_so_files.append(runtime_output)

    manifest = {
        'schemaVersion': 1,
        'abi': ABI,
        'minAndroidApi': MIN_ANDROID_API,
        'libraries': libraries,
    }
    manifest_path = dist / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')

    licenses_dir = dist / 'licenses'
    collect_licenses(licenses_dir, ndk, license_sources, needs_libcxx)

    if len(selected_keys) == len(LIBRARY_SPECS):
        runtime_zip_name = f'lwjgl-{lwjgl_version}-android-arm64.zip'
    elif len(selected_keys) == 1:
        only_key = selected_keys[0]
        name_spec = LIBRARY_SPECS[only_key]['name']
        only_ver = lwjgl_version if isinstance(name_spec, str) else config['sources'][name_spec[1]]['version']
        prefix = 'lwjgl' if only_key == 'lwjgl' else f'lwjgl-{only_key}'
        runtime_zip_name = f'{prefix}-{only_ver}-android-arm64.zip'
    else:
        runtime_zip_name = f'lwjgl-partial-{lwjgl_version}-android-arm64.zip'

    runtime_package = dist / runtime_zip_name
    with zipfile.ZipFile(runtime_package, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.write(manifest_path, 'manifest.json')
        for so_file in packaged_so_files:
            archive.write(so_file, f'{ABI}/{so_file.name}')
        for path in sorted(licenses_dir.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(dist).as_posix())
    print('Package:', runtime_package, flush=True)

    packages = [runtime_package]
    if package_sources:
        all_licenses_dir = dist / 'licenses-all'
        collect_licenses(all_licenses_dir, ndk, config['sources'].keys(), True)
        sources_package = dist / f'lwjgl-{lwjgl_version}-sources.zip'
        with zipfile.ZipFile(sources_package, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, item in config['sources'].items():
                src_tar = source_archive_path(name, item)
                archive.write(src_tar, 'sources/' + src_tar.name)
            for path in sorted(all_licenses_dir.rglob('*')):
                if path.is_file():
                    archive.write(path, ('licenses/' + path.relative_to(all_licenses_dir).as_posix()))
            for recipe_file in ('build.py', 'CMakeLists.txt', 'patches.json', 'build-manifest.json', 'LICENSE', 'README.md', 'THIRD-PARTY.md'):
                archive.write(ROOT / recipe_file, 'build-recipe/' + recipe_file)
            for cmake_file in sorted((ROOT / 'cmake').rglob('*')):
                if cmake_file.is_file():
                    archive.write(cmake_file, 'build-recipe/' + cmake_file.relative_to(ROOT).as_posix())
            archive.write(ROOT / 'README.md', 'README.md')
            archive.write(ROOT / 'THIRD-PARTY.md', 'THIRD-PARTY.md')
        shutil.rmtree(all_licenses_dir)
        print('Sources package:', sources_package, flush=True)
        packages.append(sources_package)

    return packages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ndk', default=os.getenv('ANDROID_NDK_HOME') or os.getenv('ANDROID_NDK_ROOT'))
    parser.add_argument('--sdk', default=os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT') or '')
    parser.add_argument('--jobs', type=int, default=min(os.cpu_count() or 2, 8))
    parser.add_argument('--only', action='append', choices=list(LIBRARY_SPECS.keys()),
                        help='Build and package only the specified component(s) for partial hotfix updates')
    parser.add_argument('--fetch-only', action='store_true')
    parser.add_argument('--offline', action='store_true', help='Use previously fetched source trees')
    args = parser.parse_args()

    config = json.loads((ROOT / 'build-manifest.json').read_text(encoding='utf-8'))
    if not args.offline:
        fetch(config)
    else:
        verify_offline_sources(config)
    if args.fetch_only:
        return

    patch_sources()
    if not args.ndk:
        parser.error('Pass --ndk or set ANDROID_NDK_HOME')
    ndk = Path(args.ndk).resolve()
    toolchain = ndk / 'build/cmake/android.toolchain.cmake'
    if not toolchain.is_file():
        parser.error('Invalid NDK: ' + str(ndk))

    selected_keys = list(LIBRARY_SPECS.keys()) if not args.only else [k for k in LIBRARY_SPECS if k in args.only]
    is_full_build = len(selected_keys) == len(LIBRARY_SPECS)

    sdk = Path(args.sdk).resolve() if args.sdk else Path()
    cmake = executable('cmake', sdk)
    ninja = executable('ninja', sdk)
    build = ROOT / 'build' / f'{ABI}-api{MIN_ANDROID_API}'
    temporary = build / 'tmp'
    temporary.mkdir(parents=True, exist_ok=True)
    for variable in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[variable] = str(temporary)

    run([cmake, '-S', ROOT, '-B', build, '-G', 'Ninja',
         f'-DCMAKE_MAKE_PROGRAM={ninja.as_posix()}', f'-DCMAKE_TOOLCHAIN_FILE={toolchain.as_posix()}',
         f'-DANDROID_ABI={ABI}', f'-DANDROID_PLATFORM=android-{MIN_ANDROID_API}',
         '-DANDROID_STL=c++_shared', '-DCMAKE_BUILD_TYPE=Release',
         f'-DPYTHON_EXECUTABLE={Path(sys.executable).as_posix()}',
         f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}',
         f'-DPython_EXECUTABLE={Path(sys.executable).as_posix()}',
         '-DCMAKE_POLICY_VERSION_MINIMUM=3.5'])

    targets = [LIBRARY_SPECS[key]['target'] for key in selected_keys]
    run([cmake, '--build', build, '--parallel', args.jobs, '--target', *targets])

    dist = ROOT / 'dist'
    if dist.exists():
        shutil.rmtree(dist)
    for key in selected_keys:
        run([cmake, '--install', build, '--prefix', dist, '--component', key])

    packages = audit_and_package(ndk, config, selected_keys, package_sources=is_full_build)
    (dist / 'SHA256SUMS').write_text(
        ''.join(digest(package) + '  ' + package.name + '\n' for package in packages),
        encoding='utf-8',
    )


if __name__ == '__main__':
    main()
