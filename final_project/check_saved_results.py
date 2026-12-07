"""Fast independent audit of published metrics; no OCR or generated outputs needed."""
from pathlib import Path
import csv,hashlib,json,re
import numpy as np

ROOT=Path(__file__).resolve().parent
load=lambda p:json.loads(p.read_text())
rows=load(ROOT/'results/rows.json');summary=load(ROOT/'results/summary.json');manifest=load(ROOT/'data/manifest.json')
assert len(rows)==7680
with (ROOT/'results/metrics.csv').open() as f:assert len(list(csv.DictReader(f)))==len(rows)
val={r['id'] for r in manifest if r['split']=='validation'};test={r['id'] for r in manifest if r['split']=='test'}
assert len(val)==32 and len(test)==128 and not val&test and min(val|test)==30
for r in manifest:
    path=ROOT/f'data/original/{r["id"]:03d}.png'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==r['image_sha256'],path
for r in rows:
    assert r['id'] in test
    assert '\t' not in r['ocr_text'] and '\n' not in r['ocr_text']
    assert abs(r['cer']-r['errors']/r['gt_characters'])<1e-12
for g in summary['groups']:
    rs=[r for r in rows if (r['artifact'],r['method'])==(g['artifact'],g['method'])]
    assert len(rs)==384
    for key in ['psnr','ssim','cer','exact']:assert abs(np.mean([r[key] for r in rs])-g[key])<1e-10
for art in ['low_light','motion_blur','combined']:
    for sid in sorted({r['sid'] for r in rows}):
        group=[r for r in rows if r['artifact']==art and r['sid']==sid]
        candidates=[r for r in group if r['method'] not in ['ConfidenceOnly','OCRSelect']]
        for method,score in [('ConfidenceOnly','ocr_confidence'),('OCRSelect','ocr_mass')]:
            chosen=next(r for r in group if r['method']==method)
            assert abs(chosen[score]-max(r[score] for r in candidates))<1e-12
            source=next(r for r in candidates if r['method']==chosen['selected'])
            for key in ['image','cer','psnr','ssim','ocr_text']:assert source[key]==chosen[key]
print('Verified: 160 original hashes, disjoint splits, 7680 records, all aggregates and 2304 selector decisions.')
