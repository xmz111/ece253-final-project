"""Download only the seven pinned author examples; verify every file hash."""
from pathlib import Path
import hashlib,json,urllib.request

ROOT=Path(__file__).resolve().parent
dest=ROOT.parent/'project_update/data/public';dest.mkdir(parents=True,exist_ok=True)
manifest=ROOT/'data/public_provenance.json'
records=json.loads(manifest.read_text())
for r in records:
    path=dest/r['filename']
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==r['sha256']:
        print('Verified',r['filename']);continue
    data=urllib.request.urlopen(r['url'],timeout=60).read()
    assert hashlib.sha256(data).hexdigest()==r['sha256'],r['filename']
    path.write_bytes(data);print('Downloaded',r['filename'])
(dest/'provenance.json').write_text(manifest.read_text())
