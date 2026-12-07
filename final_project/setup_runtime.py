"""Extract the pinned Ubuntu 26.04 OCR packages without installing system files."""
from pathlib import Path
import hashlib, json, os, subprocess

ROOT=Path(__file__).resolve().parent
tools=ROOT/'tools';dest=tools/'runtime';dest.mkdir(parents=True,exist_ok=True)
packages=sorted(tools.glob('*.deb'))
if len(packages)!=6:raise SystemExit('Expected six pinned OCR .deb files in final_project/tools.')
manifest=tools/'packages.json'
if manifest.exists():
    expected=json.loads(manifest.read_text())
    for package in packages:
        assert hashlib.sha256(package.read_bytes()).hexdigest()==expected[package.name]['sha256'],package.name
for package in packages:
    subprocess.run(['dpkg-deb','-x',str(package),str(dest)],check=True)
env=dict(os.environ,LD_LIBRARY_PATH=str(dest/'usr/lib/x86_64-linux-gnu'),TESSDATA_PREFIX=str(dest/'usr/share/tesseract-ocr/5/tessdata'))
subprocess.run([str(dest/'usr/bin/tesseract'),'--version'],env=env,check=True)
model=dest/'usr/share/tesseract-ocr/5/tessdata/eng.traineddata'
expected='7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2'
assert hashlib.sha256(model.read_bytes()).hexdigest()==expected
print('OCR runtime extracted and English model hash verified.')
