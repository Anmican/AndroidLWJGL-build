import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.cache'
BUILD = ROOT / 'build'
SOURCES = BUILD / 'sources'
TEMP = BUILD / 'tmp'

ABI = 'arm64-v8a'
MIN_ANDROID_API = 29


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
