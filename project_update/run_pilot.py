#!/usr/bin/env python3
"""Reproduce the update's small classical-restoration pilot; never invent results.

Public source files and pinned provenance are in data/public. Original images are
procedurally rendered, NOT camera collected. No OSIE or CGR inference is run.
"""
from pathlib import Path
import csv
import hashlib
import json
import platform
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
OUT = ROOT / 'results'
SEED = 253
W, H = 512, 360
SIGMAS = [8.0, 30.0, 90.0]
SEVERITIES = [
    dict(name='mild', gamma=1.6, beta=.72, read_noise=.004, length=7),
    dict(name='medium', gamma=2.1, beta=.48, read_noise=.008, length=17),
    dict(name='severe', gamma=2.9, beta=.25, read_noise=.015, length=31),
]


def font(size, bold=False):
    folder = ROOT/'fonts'
    if not folder.exists(): folder = Path('/usr/share/fonts/truetype/dejavu')
    return ImageFont.truetype(str(folder/('DejaVuSans' + ('-Bold' if bold else '') + '.ttf')), size)


def render_original(i):
    rng = np.random.default_rng(SEED + i)
    yy, xx = np.mgrid[:H, :W]
    color = rng.uniform([25, 45, 55], [80, 110, 125])
    arr = color + 18 * (xx[..., None] / W) + 12 * (yy[..., None] / H)
    arr += rng.normal(0, 1.4, (H, W, 3))
    im = Image.fromarray(np.uint8(np.clip(arr, 0, 255)))
    d = ImageDraw.Draw(im)
    dx, dy = int(rng.integers(-12, 13)), int(rng.integers(-9, 10))
    x, y = 45 + dx, 28 + dy
    paper = tuple(int(v) for v in rng.integers(227, 251, 3))
    accent = [(230, 154, 58), (54, 137, 130), (87, 117, 180)][i % 3]
    d.rounded_rectangle((x, y, x+420, y+306), radius=8, fill=paper)
    d.rectangle((x, y+8, x+420, y+62), fill=accent)
    titles = ['ECE 253 MARKET', 'PRODUCT LABEL', 'CAMPUS CAFE']
    strings = [titles[i % 3], f'SAMPLE ID: {i:04d}']
    d.text((x+20, y+19), strings[0], font=font(25, True), fill=(16, 29, 40))
    d.text((x+22, y+77), strings[1], font=font(20, True), fill=(23, 33, 43))
    d.line((x+22, y+110, x+397, y+110), fill=(80, 83, 82), width=2)
    if i % 3 == 1:
        lines = [f'MODEL: Q{int(rng.integers(100,999))}-X', f'SERIAL: {int(rng.integers(100000,999999))}', 'RATING: 12 V / 2 A']
    else:
        names = ['FILTER', 'CAMERA', 'CABLE'] if i % 3 == 0 else ['COFFEE', 'SANDWICH', 'JUICE']
        vals = rng.integers(150, 2999, 3)
        lines = [f'{n:<10} ${v/100:.2f}' for n, v in zip(names, vals)]
    for j, line in enumerate(lines):
        d.text((x+22, y+125+j*36), line, font=font(int(rng.integers(19,23))), fill=(25, 33, 39))
    strings += lines
    d.line((x+22, y+241, x+397, y+241), fill=(80, 83, 82), width=2)
    bottom = f'CHECK CODE: {int(rng.integers(1000,9999))}'
    strings.append(bottom)
    d.text((x+22, y+259), bottom, font=font(21, True), fill=(23, 33, 43))
    return im, strings


def quantize(arr):
    return np.rint(np.clip(arr, 0, 1) * 255).astype(np.uint8)


def as_float(im):
    return np.asarray(im, dtype=np.float64) / 255.0


def save(arr, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(quantize(arr)).save(path)


def low_light(clean, cfg, seed):
    rng = np.random.default_rng(seed)
    signal = cfg['beta'] * clean ** cfg['gamma']
    photons = 650 * cfg['beta']
    obs = rng.poisson(signal * photons) / photons
    obs += rng.normal(0, cfg['read_noise'], obs.shape)
    obs[..., 2] *= 1.06
    return quantize(obs) / 255.0


def motion_kernel(length, angle):
    n = 2 * int(np.ceil(length / 2)) + 1
    center = n // 2
    k = np.zeros((n, n), dtype=np.float64)
    t = np.linspace(-(length-1)/2, (length-1)/2, length*16)
    xs = center + t * np.cos(np.deg2rad(angle))
    ys = center + t * np.sin(np.deg2rad(angle))
    for x, y in zip(xs, ys):
        x0, y0 = int(np.floor(x)), int(np.floor(y))
        fx, fy = x-x0, y-y0
        for ox, oy, v in [(0,0,(1-fx)*(1-fy)),(1,0,fx*(1-fy)),(0,1,(1-fx)*fy),(1,1,fx*fy)]:
            if 0 <= y0+oy < n and 0 <= x0+ox < n:
                k[y0+oy,x0+ox] += v
    return k/k.sum()


def blur_image(clean, kernel, seed):
    rng = np.random.default_rng(seed)
    out = np.stack([ndimage.convolve(clean[...,c], kernel, mode='reflect') for c in range(3)], axis=-1)
    out += rng.normal(0, 1.2/255, out.shape)
    return quantize(out) / 255.0


def msrcr(obs):
    """MSR + logarithmic color restoration, with fixed percentile normalization."""
    pad = 96
    x = np.pad(obs + 1/255, ((pad,pad),(pad,pad),(0,0)), mode='reflect')
    f = np.fft.fftn(x, axes=(0,1))
    response = np.zeros_like(x)
    for sigma in SIGMAS:
        # Spatial filtering only; channels are never blurred together.
        smooth = np.stack([np.fft.ifftn(ndimage.fourier_gaussian(f[...,c],sigma)).real for c in range(3)],axis=-1)
        response += (np.log(x) - np.log(np.maximum(smooth,1e-8))) / len(SIGMAS)
    cr = np.log(125*x) - np.log(x.sum(axis=-1,keepdims=True))
    raw = (response*cr)[pad:-pad,pad:-pad]
    out = np.empty_like(raw)
    for c in range(3):
        lo,hi = np.percentile(raw[...,c],[1,99])
        out[...,c] = (raw[...,c]-lo)/max(hi-lo,1e-8)
    return quantize(out)/255.0


def wiener(obs, kernel, regularization):
    pad = 40
    x = np.pad(obs, ((pad,pad),(pad,pad),(0,0)), mode='reflect')
    kh,kw = kernel.shape
    psf = np.zeros(x.shape[:2]); psf[:kh,:kw] = kernel
    psf = np.roll(np.roll(psf,-(kh//2),axis=0),-(kw//2),axis=1)
    transfer = np.fft.fft2(psf)
    inv = transfer.conj() / (np.abs(transfer)**2 + regularization)
    out = np.fft.ifft2(np.fft.fft2(x,axes=(0,1))*inv[...,None],axes=(0,1)).real
    return quantize(out[pad:-pad,pad:-pad])/255.0


def metrics(ref, out):
    # Same 16-pixel border crop for both input and restored images.
    a,b = ref[16:-16,16:-16], out[16:-16,16:-16]
    return dict(psnr=float(peak_signal_noise_ratio(a,b,data_range=1)),
                ssim=float(structural_similarity(a,b,data_range=1,channel_axis=-1,gaussian_weights=True,sigma=1.5,use_sample_covariance=False)))


def blind_candidate(obs, kreg):
    """Simple, explicitly limited sharpness-only kernel search; never uses GT."""
    best = None
    trials = []
    for length in [3,5,7,9]:
        for angle in [0,30,60,90,120,150]:
            out = wiener(obs,motion_kernel(length,angle),kreg)
            gray = out.mean(axis=-1)[16:-16,16:-16]
            # Fixed lightly smoothed gradient score reduces pixel noise sensitivity.
            smooth = ndimage.gaussian_filter(gray,.8)
            gx,gy = np.gradient(smooth)
            score = float(np.mean(gx*gx+gy*gy))
            trials.append(dict(length=length,angle=angle,score=score))
            if best is None or score > best[0]:
                best = score,out,length,angle
    return best[1],dict(length=best[2],angle=best[3],score=best[0],criterion='mean squared gradient after sigma=0.8 smoothing',trials=trials)


def main():
    OUT.mkdir(exist_ok=True)
    originals=[]; manifest=[]
    for i in range(30):
        im, strings = render_original(i)
        split = 'validation' if i < 6 else 'test'
        path = DATA/'original'/f'source_{i:03d}.png'; path.parent.mkdir(parents=True,exist_ok=True);im.save(path)
        originals.append(as_float(im))
        manifest.append(dict(id=i,split=split,source='procedural render; not sensor capture',seed=SEED+i,text=strings,path=str(path.relative_to(ROOT))))
    (DATA/'original/manifest.json').write_text(json.dumps(manifest,indent=2))
    samples=[]
    for i,clean in enumerate(originals):
        angle = float(np.random.default_rng(SEED+1000+i).uniform(0,180))
        for j,cfg in enumerate(SEVERITIES):
            seed = SEED+10000+i*10+j
            low = low_light(clean,cfg,seed)
            k = motion_kernel(cfg['length'],angle)
            blur = blur_image(clean,k,seed+5000)
            sid=f'{i:03d}_{cfg["name"]}'
            for artifact,obs in [('low_light',low),('motion_blur',blur)]:
                save(obs,DATA/'degraded'/artifact/f'{sid}.png')
            np.save(DATA/'degraded/motion_blur'/f'{sid}_kernel.npy',k)
            samples.append(dict(id=i,sid=sid,split=manifest[i]['split'],severity=cfg['name'],params={**cfg,'angle':angle,'seed':seed},clean=clean,low_light=low,motion_blur=blur,kernel=k))
    print('Generated 30 original layouts and 180 degraded images.',flush=True)
    # Select a single K on six disjoint source layouts; never on public/test GT.
    tuning=[]
    for kreg in [.001,.003,.01,.03,.1]:
        vals=[metrics(s['clean'],wiener(s['motion_blur'],s['kernel'],kreg)) for s in samples if s['split']=='validation']
        tuning.append(dict(K=kreg,mean_validation_psnr=float(np.mean([v['psnr'] for v in vals])),mean_validation_ssim=float(np.mean([v['ssim'] for v in vals]))))
    kreg=max(tuning,key=lambda x:x['mean_validation_psnr'])['K']
    print('Validation selected K=',kreg,flush=True)
    rows=[]
    for s in samples:
        if s['split']!='test': continue
        for artifact, method in [('low_light','MSRCR'),('motion_blur','Wiener')]:
            obs=s[artifact]
            start=time.perf_counter()
            restored=msrcr(obs) if artifact=='low_light' else wiener(obs,s['kernel'],kreg)
            elapsed=time.perf_counter()-start
            save(restored,OUT/'original'/artifact/f'{s["sid"]}.png')
            for label,img in [('Input',obs),(method,restored)]:
                rows.append(dict(dataset='Original rendered',artifact=artifact,id=s['sid'],severity=s['severity'],method=label,seconds=elapsed if label!='Input' else 0,**metrics(s['clean'],img)))
    # Public examples are resized once to a 512-pixel long edge for the pilot.
    public_selection={}
    for p in sorted((DATA/'public').glob('public_lol_*.png')):
        im=Image.open(p).convert('RGB'); im.thumbnail((512,512),Image.Resampling.LANCZOS)
        obs=as_float(im); start=time.perf_counter(); result=msrcr(obs);elapsed=time.perf_counter()-start
        save(obs,OUT/'public'/f'{p.stem}_input.png');save(result,OUT/'public'/f'{p.stem}_MSRCR.png')
        rows.append(dict(dataset='LOL public examples',artifact='low_light',id=p.stem,severity='not labeled',method='MSRCR',seconds=elapsed,psnr=None,ssim=None))
    for name in ['Flower','Istanbul']:
        ims=[]
        for kind in ['blur','sharp']:
            im=Image.open(DATA/'public'/f'gopro_{name}_{kind}.png').convert('RGB');im.thumbnail((512,512),Image.Resampling.LANCZOS);ims.append(as_float(im))
        obs,ref=ims
        start=time.perf_counter();result,chosen=blind_candidate(obs,kreg);elapsed=time.perf_counter()-start
        public_selection[name]=chosen
        for label,img in [('input',obs),('reference',ref),('Wiener',result)]:save(img,OUT/'public'/f'gopro_{name}_{label}.png')
        for label,img in [('Input',obs),('Wiener',result)]:
            rows.append(dict(dataset='GoPro public examples',artifact='motion_blur',id=name,severity='not labeled',method=label,seconds=elapsed if label!='Input' else 0,**metrics(ref,img)))
    fields=['dataset','artifact','id','severity','method','psnr','ssim','seconds']
    with (OUT/'metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    groups=[]
    for dataset,artifact,method in sorted(set((r['dataset'],r['artifact'],r['method']) for r in rows)):
        rs=[r for r in rows if (r['dataset'],r['artifact'],r['method'])==(dataset,artifact,method)]
        g=dict(dataset=dataset,artifact=artifact,method=method,n=len(rs))
        for key in ['psnr','ssim','seconds']:
            vals=[r[key] for r in rs if r[key] is not None]
            g[key+'_mean']=float(np.mean(vals)) if vals else None
            g[key+'_std']=float(np.std(vals,ddof=1)) if len(vals)>1 else None
        groups.append(g)
    summary=dict(seed=SEED,counts=dict(original_sources=30,validation_sources=6,test_sources=24,test_pairs_per_artifact=72,public_low_light=3,public_blur=2,camera_captured=0),msrcr=dict(sigmas=SIGMAS,percentiles=[1,99],color_alpha=125),wiener=dict(K=kreg,validation=tuning,public_kernel_selection=public_selection),evaluation=dict(resolution='original 512x360; public max side 512',border_crop=16,color='RGB',ssim='Gaussian sigma 1.5, population covariance, data_range=1; average across RGB channels',test_scope='Pilot only; not full LOL/GoPro benchmark',figure_selection='First test layout 006, medium severity; first public file/name alphabetically; chosen before outputs'),groups=groups,python=platform.python_version())
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2))
    (DATA/'degradation_manifest.json').write_text(json.dumps([{k:v for k,v in s.items() if k not in ['clean','low_light','motion_blur','kernel']} for s in samples],indent=2))
    print(json.dumps(groups,indent=2),flush=True)


if __name__=='__main__':main()
