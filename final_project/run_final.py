#!/usr/bin/env python3
"""CPU experiment for the ECE 253 final. All scores come from saved images.

No sensor capture or generative model is claimed. The original renderer and
MSRCR/Wiener implementations are reused from the November pilot. New source
IDs 30..189 are disjoint from the exploratory pilot's IDs 0..29.
"""
from __future__ import annotations
import os
os.environ['OMP_THREAD_LIMIT'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
from pathlib import Path
import argparse, csv, hashlib, io, json, platform, re, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing
import numpy as np
from PIL import Image
from scipy import ndimage, fft, signal
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent/'project_update'
sys.path.insert(0,str(OLD))
import run_pilot as pilot
DATA, RES = ROOT/'data', ROOT/'results'
RUNTIME = ROOT/'tools/runtime'
BIN = RUNTIME/'usr/bin/tesseract'
ENV = dict(os.environ, LD_LIBRARY_PATH=str(RUNTIME/'usr/lib/x86_64-linux-gnu'),
           TESSDATA_PREFIX=str(RUNTIME/'usr/share/tesseract-ocr/5/tessdata'))
SEED = 253
ARTIFACTS = ['low_light','motion_blur','combined']
SPLITS = {'validation':list(range(30,62)), 'test':list(range(62,190))}
SEVERITIES = pilot.SEVERITIES

def dump(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,indent=2,allow_nan=False))

def read(path): return json.loads(path.read_text())
def load_image(path): return np.asarray(Image.open(path).convert('RGB'),dtype=np.float64)/255
def q(x): return pilot.quantize(x)/255.
def norm(s): return re.sub(r'[^A-Z0-9]','',s.upper())

def edit_distance(a,b):
    v=list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        z=[i]
        for j,cb in enumerate(b,1): z.append(min(z[-1]+1,v[j]+1,v[j-1]+(ca!=cb)))
        v=z
    return v[-1]

def parse_tsv(tsv):
    # Tesseract TSV contains raw word strings, not CSV-quoted fields. A word
    # starting with a quote must never absorb subsequent rows as CSV text.
    words=[]
    for r in csv.DictReader(io.StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE):
        if int(r['level'])==5 and r.get('text','').strip():
            words.append({'text':r['text'],'confidence':max(0.,float(r['conf']))})
    return words

def ocr(im):
    """Fixed engine, English, PSM 6, original resolution, no GT-dependent crop."""
    raw=pilot.quantize(im)
    digest=hashlib.sha256(raw.tobytes()+str(raw.shape).encode()).hexdigest()
    path=RES/'ocr_cache'/f'{digest}.json'
    if path.exists():
        cached=read(path)
        if cached.get('parser_version')==2:return cached
    buf=io.BytesIO();Image.fromarray(raw).save(buf,format='PNG')
    t=time.perf_counter()
    p=subprocess.run([str(BIN),'stdin','stdout','--psm','6','-l','eng','tsv'],
                     input=buf.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                     check=True,env=ENV,timeout=45)
    elapsed=time.perf_counter()-t
    tsv=p.stdout.decode()
    words=parse_tsv(tsv)
    txt=' '.join(r['text'] for r in words)
    n=sum(len(norm(r['text'])) for r in words)
    # Confidence-only ablation uses the same character-weighted confidence.
    mass=sum(len(norm(r['text']))*r['confidence']/100 for r in words)
    result=dict(parser_version=2,raw_tsv=tsv,text=txt,normalized=norm(txt),characters=n,confidence_mass=mass,
                confidence=mass/max(n,1),seconds=elapsed,words=words)
    dump(path,result)
    return result

def measure(ref,out,truth=None):
    a,b=ref[16:-16,16:-16],out[16:-16,16:-16]
    mse=float(np.mean((a-b)**2))
    r=dict(psnr=float(10*np.log10(1/mse)) if mse else None,
           ssim=float(structural_similarity(a,b,data_range=1,channel_axis=-1,
                      gaussian_weights=True,sigma=1.5,use_sample_covariance=False)))
    if truth is not None:
        o=ocr(out);gt=norm(' '.join(truth));err=edit_distance(gt,o['normalized'])
        r.update(cer=err/len(gt),errors=err,gt_characters=len(gt),
                 exact=int(gt==o['normalized']),ocr_text=o['text'],
                 ocr_confidence=o['confidence'],ocr_mass=o['confidence_mass'],
                 ocr_seconds=o['seconds'])
    return r

def linear_blur(x,k):
    p=k.shape[0]//2
    a=np.pad(x,((p,p),(p,p),(0,0)),mode='reflect')
    return signal.fftconvolve(a,k[:,:,None],mode='same',axes=(0,1))[p:-p,p:-p]

def gamma_enhance(x,exponent,denoise=False):
    # Pixel-adaptive exposure; one exponent fixed using validation OCR.
    a=ndimage.gaussian_filter(x,(.65,.65,0),mode='reflect') if denoise else x
    white=max(float(np.quantile(a,.995)),.05)
    return q(np.clip(a/white,0,1)**exponent)

def rl(x,k,iterations):
    """Early-stopped Richardson--Lucy, reflect padding and FFT convolution.

    The known PSF is the same privileged input used by Wiener. No GT image or
    text enters this operator. All public experiments use estimated kernels.
    """
    h,w=x.shape[:2];pad=40
    fh,fw=fft.next_fast_len(h+2*pad),fft.next_fast_len(w+2*pad)
    obs=np.pad(x,((pad,fh-h-pad),(pad,fw-w-pad),(0,0)),mode='reflect')
    psf=np.zeros((fh,fw));kh,kw=k.shape;psf[:kh,:kw]=k
    psf=np.roll(np.roll(psf,-(kh//2),axis=0),-(kw//2),axis=1)
    # kh and kw are odd. Explicit center avoids a one-pixel phase shift.
    H=fft.rfft2(psf)[:,:,None]
    est=np.maximum(obs,.01)
    for _ in range(iterations):
        pred=fft.irfft2(fft.rfft2(est,axes=(0,1))*H,s=(fh,fw),axes=(0,1))
        ratio=obs/np.maximum(pred,1e-6)
        est*=np.maximum(fft.irfft2(fft.rfft2(ratio,axes=(0,1))*H.conj(),s=(fh,fw),axes=(0,1)),0)
        est=np.minimum(est,4.)
    return q(est[pad:pad+h,pad:pad+w])

def prepare():
    records=[]
    for split,ids in SPLITS.items():
        for i in ids:
            im,strings=pilot.render_original(i);clean=pilot.as_float(im)
            path=DATA/'original'/f'{i:03d}.png';path.parent.mkdir(parents=True,exist_ok=True);im.save(path)
            angle=float(np.random.default_rng(SEED+1000+i).uniform(0,180))
            records.append(dict(id=i,split=split,strings=strings,seed=SEED+i,
                                source='original procedural render; no physical sensor',
                                image_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            for j,cfg in enumerate(SEVERITIES):
                sid=f'{i:03d}_{cfg["name"]}';seed=SEED+10000+i*10+j
                k=pilot.motion_kernel(cfg['length'],angle)
                blurred=linear_blur(clean,k)
                low=pilot.low_light(clean,cfg,seed)
                motion=q(blurred+np.random.default_rng(seed+5000).normal(0,1.2/255,clean.shape))
                both=pilot.low_light(np.clip(blurred,0,1),cfg,seed+10000)
                for art,img in zip(ARTIFACTS,[low,motion,both]):pilot.save(img,DATA/art/f'{sid}.png')
                kd=DATA/'kernels';kd.mkdir(exist_ok=True);np.save(kd/f'{sid}.npy',k)
                dump(DATA/'parameters'/f'{sid}.json',dict(id=i,split=split,severity=cfg['name'],
                       angle=angle,**{a:b for a,b in cfg.items() if a!='name'},
                       low_seed=seed,blur_seed=seed+5000,combined_seed=seed+10000))
        print('Prepared',split,len(ids),'sources',flush=True)
    dump(DATA/'manifest.json',records)
    dump(ROOT/'protocol.json',dict(seed=SEED,splits=SPLITS,old_pilot_excluded=list(range(30)),
        artifacts=ARTIFACTS,severities=SEVERITIES,resolution=[512,360],
        evaluation='RGB PSNR/SSIM with 16 px border crop; OCR on full 512x360 image',
        ocr='Tesseract 5.5.0, eng, PSM 6, no resize; uppercase alphanumeric CER',
        selector='argmax sum(normalized word length * word confidence / 100); input included',
        confidence_ablation='argmax character-weighted mean confidence',
        tuning='Gamma exponent, Wiener K and RL iterations chosen by mean validation CER; lower runtime parameter wins ties',
        main_figure='First test source ID 62, medium severity, chosen before test evaluation',
        public_figure='First filename alphabetically: LOL 1 and GoPro Flower',
        independent_unit='source layout; three severity variants are not independent samples',
        limitations=['No physical-camera acquisition','Only three shared layout families',
                     'Known synthetic kernels','Tiny public example sets','No neural image editor evaluation']))

def tune_one(task):
    i,j=task;cfg=SEVERITIES[j];sid=f'{i:03d}_{cfg["name"]}'
    ref=load_image(DATA/'original'/f'{i:03d}.png');truth=pilot.render_original(i)[1]
    lo=load_image(DATA/'low_light'/f'{sid}.png');bl=load_image(DATA/'motion_blur'/f'{sid}.png')
    k=np.load(DATA/'kernels'/f'{sid}.npy');rows=[]
    for kind,params in [('Gamma',[.5,.7,1.0]),('Wiener',[.001,.003,.01,.03]),('RL',[8,16,32])]:
        for value in params:
            start=time.perf_counter()
            out=gamma_enhance(lo,value) if kind=='Gamma' else pilot.wiener(bl,k,value) if kind=='Wiener' else rl(bl,k,value)
            seconds=time.perf_counter()-start
            m=measure(ref,out,truth)
            rows.append(dict(id=i,severity=cfg['name'],method=kind,value=value,seconds=seconds,**m))
    dump(RES/'tuning_cache'/f'{sid}.json',rows)
    return rows

def run_pool(fn,tasks,label):
    results=[];start=time.time()
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('fork')) as pool:
        futures={pool.submit(fn,t):t for t in tasks}
        for n,f in enumerate(as_completed(futures),1):
            results.extend(f.result())
            if n%12==0 or n==len(tasks):print(f'{label}: {n}/{len(tasks)} tasks, {time.time()-start:.1f}s',flush=True)
    return results

def tune():
    tasks=[(i,j) for i in SPLITS['validation'] for j in range(3)]
    rows=[];todo=[]
    for i,j in tasks:
        p=RES/'tuning_cache'/f'{i:03d}_{SEVERITIES[j]["name"]}.json'
        if p.exists():rows.extend(read(p))
        else:todo.append((i,j))
    rows+=run_pool(tune_one,todo,'Tune') if todo else []
    sums=[];chosen={}
    for method in ['Gamma','Wiener','RL']:
        for v in sorted({r['value'] for r in rows if r['method']==method}):
            rs=[r for r in rows if r['method']==method and r['value']==v]
            sums.append(dict(method=method,value=v,n=len(rs),cer=float(np.mean([r['cer'] for r in rs])),psnr=float(np.mean([r['psnr'] for r in rs]))))
        chosen[method]=min([s for s in sums if s['method']==method],key=lambda s:(s['cer'],s['value']))['value']
    dump(RES/'tuning.json',dict(summary=sums,chosen=chosen))
    dump(RES/'tuning_rows.json',rows)
    print('Locked parameters:',chosen,flush=True)

def candidates(obs,k,artifact,params):
    out={'Input':obs};times={'Input':0.}
    def add(name,fn):
        t=time.perf_counter();out[name]=fn();times[name]=time.perf_counter()-t
    g=params['Gamma'];it=int(params['RL']);reg=params['Wiener']
    if artifact=='low_light':
        add('MSRCR',lambda:pilot.msrcr(obs))
        add('Gamma',lambda:gamma_enhance(obs,g))
        add('DenoisedGamma',lambda:gamma_enhance(obs,g,True))
    elif artifact=='motion_blur':
        add('Wiener',lambda:pilot.wiener(obs,k,reg))
        add('RL',lambda:rl(obs,k,it))
    else:
        add('EnhanceOnly',lambda:gamma_enhance(obs,g,True))
        add('EnhanceThenWiener',lambda:pilot.wiener(gamma_enhance(obs,g,True),k,reg))
        add('WienerThenEnhance',lambda:gamma_enhance(pilot.wiener(obs,k,reg),g,True))
        add('EnhanceThenRL',lambda:rl(gamma_enhance(obs,g,True),k,it))
        add('RLThenEnhance',lambda:gamma_enhance(rl(obs,k,it),g,True))
        add('MSRCRThenWiener',lambda:pilot.wiener(pilot.msrcr(obs),k,reg))
    return out,times

def evaluate_one(task):
    i,j=task;sid=f'{i:03d}_{SEVERITIES[j]["name"]}'
    cached=RES/'test_cache'/f'{sid}.json'
    if cached.exists():return read(cached)
    ref=load_image(DATA/'original'/f'{i:03d}.png');truth=pilot.render_original(i)[1]
    k=np.load(DATA/'kernels'/f'{sid}.npy');params=read(RES/'tuning.json')['chosen'];rows=[]
    for art in ARTIFACTS:
        obs=load_image(DATA/art/f'{sid}.png');outs,times=candidates(obs,k,art,params)
        temp=[]
        for method,out in outs.items():
            path=RES/'images'/art/sid/f'{method}.png';pilot.save(out,path)
            # Evaluate exactly the saved/quantized RGB output.
            temp.append(dict(dataset='Rendered test',id=i,sid=sid,severity=SEVERITIES[j]['name'],
                       artifact=art,method=method,seconds=times[method],selected=method,
                       image=str(path.relative_to(ROOT)),**measure(ref,out,truth)))
        # Selection has no access to reference, labels or any accuracy metric.
        # Those metrics are only carried forward after the candidate is chosen.
        infos={name:ocr(out) for name,out in outs.items()}
        selected=max(outs,key=lambda name:infos[name]['confidence_mass'])
        conf_only=max(outs,key=lambda name:infos[name]['confidence'])
        total_time=sum(times.values())+sum(x['seconds'] for x in infos.values())
        for name,choice in [('OCRSelect',selected),('ConfidenceOnly',conf_only)]:
            r=dict(next(r for r in temp if r['method']==choice))
            r.update(method=name,selected=choice,seconds=total_time)
            temp.append(r)
        rows.extend(temp)
    dump(cached,rows);return rows

def evaluate():
    rows=run_pool(evaluate_one,[(i,j) for i in SPLITS['test'] for j in range(3)],'Test')
    rows.sort(key=lambda r:(r['id'],r['severity'],r['artifact'],r['method']))
    dump(RES/'rows.json',rows)
    fields=list(rows[0])
    with (RES/'metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    clean=[]
    for i in SPLITS['test']:
        ref=load_image(DATA/'original'/f'{i:03d}.png');o=ocr(ref);gt=norm(' '.join(pilot.render_original(i)[1]))
        clean.append(dict(id=i,cer=edit_distance(gt,o['normalized'])/len(gt),text=o['text']))
    dump(RES/'clean_ocr.json',clean)

def public():
    params=read(RES/'tuning.json')['chosen'];rows=[];provenance=read(OLD/'data/public/provenance.json')
    for p in sorted((OLD/'data/public').glob('public_lol_*.png')):
        im=Image.open(p).convert('RGB');im.thumbnail((512,512),Image.Resampling.LANCZOS);obs=pilot.as_float(im)
        outs,times=candidates(obs,None,'low_light',params)
        for name,out in outs.items():
            path=RES/'public'/p.stem/f'{name}.png';pilot.save(out,path)
            rows.append(dict(dataset='LOL author examples',id=p.stem,method=name,artifact='low_light',
                             image=str(path.relative_to(ROOT)),seconds=times[name],psnr=None,ssim=None,
                             reason='No paired normal-light reference; no text ground truth. Visual comparison only.'))
    for name in ['Flower','Istanbul']:
        imgs=[]
        for kind in ['blur','sharp']:
            im=Image.open(OLD/'data/public'/f'gopro_{name}_{kind}.png').convert('RGB');im.thumbnail((512,512),Image.Resampling.LANCZOS);imgs.append(pilot.as_float(im))
        obs,ref=imgs
        t=time.perf_counter();_,selection=pilot.blind_candidate(obs,params['Wiener']);search_time=time.perf_counter()-t
        k=pilot.motion_kernel(selection['length'],selection['angle'])
        outs,times=candidates(obs,k,'motion_blur',params)
        dump(RES/'public'/name/'kernel_search.json',selection)
        pilot.save(ref,RES/'public'/name/'Reference.png')
        for method,out in outs.items():
            path=RES/'public'/name/f'{method}.png';pilot.save(out,path)
            rows.append(dict(dataset='GoPro author examples',id=name,method=method,artifact='motion_blur',
                             image=str(path.relative_to(ROOT)),seconds=times[method]+(search_time if method!='Input' else 0),
                             **measure(ref,out),reason='Estimated line PSF; tiny example set, not benchmark.'))
        # An additional external-domain stress test: apply the same fixed medium
        # low-light simulator to the real blurred input. Not native joint capture.
        obs2=pilot.low_light(obs,SEVERITIES[1],SEED+70000+len(name))
        outs,times=candidates(obs2,k,'combined',params)
        pilot.save(ref,RES/'public'/f'{name}_combined'/'Reference.png')
        for method,out in outs.items():
            path=RES/'public'/f'{name}_combined'/f'{method}.png';pilot.save(out,path)
            rows.append(dict(dataset='GoPro + simulated low light',id=name,method=method,artifact='combined',
                             image=str(path.relative_to(ROOT)),seconds=times[method],**measure(ref,out),
                             reason='Real author blur plus synthetic medium low light; same kernel estimated from original brighter blur; no OCR ground truth.'))
    dump(RES/'public_rows.json',rows);dump(DATA/'public_provenance.json',provenance)

def summarize():
    rows=read(RES/'rows.json');groups=[];severity=[]
    for art in ARTIFACTS:
        for method in sorted({r['method'] for r in rows if r['artifact']==art}):
            rr=[r for r in rows if r['artifact']==art and r['method']==method]
            g=dict(artifact=art,method=method,n=len(rr),sources=len({r['id'] for r in rr}))
            for key in ['psnr','ssim','cer','seconds','exact']:
                a=[r[key] for r in rr];g[key]=float(np.mean(a));g[key+'_sd']=float(np.std(a,ddof=1))
            g['micro_cer']=sum(r['errors'] for r in rr)/sum(r['gt_characters'] for r in rr)
            ratios=[len(norm(r['ocr_text']))/r['gt_characters'] for r in rr]
            g['recognized_length_ratio']=float(np.mean(ratios))
            g['overlength_rate']=float(np.mean(np.array(ratios)>1.5))
            g['choices']={s:sum(r['selected']==s for r in rr) for s in sorted({r['selected'] for r in rr})}
            groups.append(g)
            for sev in ['mild','medium','severe']:
                sr=[r for r in rr if r['severity']==sev]
                severity.append(dict(artifact=art,method=method,severity=sev,n=len(sr),
                    **{k:float(np.mean([r[k] for r in sr])) for k in ['psnr','ssim','cer']}))
    # Paired cluster bootstrap: average all severity variants within source first.
    rng=np.random.default_rng(SEED);boot=[]
    for art in ARTIFACTS:
        for baseline in sorted({r['method'] for r in rows if r['artifact']==art and r['method']!='OCRSelect'}):
            diffs=[]
            for i in SPLITS['test']:
                a=[r['cer'] for r in rows if r['id']==i and r['artifact']==art and r['method']=='OCRSelect']
                b=[r['cer'] for r in rows if r['id']==i and r['artifact']==art and r['method']==baseline]
                diffs.append(np.mean(a)-np.mean(b))
            d=np.array(diffs);samples=d[rng.integers(0,len(d),(4000,len(d)))].mean(axis=1)
            boot.append(dict(artifact=art,comparison='OCRSelect minus '+baseline,mean=float(d.mean()),
                             lo=float(np.quantile(samples,.025)),hi=float(np.quantile(samples,.975))))
    # Report representative and hard examples by a declared, transparent rule.
    joint=[r for r in rows if r['artifact']=='combined' and r['method']=='OCRSelect']
    failures=sorted(joint,key=lambda r:r['cer'],reverse=True)[:3]
    summary=dict(groups=groups,severity=severity,bootstrap=boot,
                 clean_cer=float(np.mean([r['cer'] for r in read(RES/'clean_ocr.json')])),
                 tuning=read(RES/'tuning.json'),counts={'original':160,'validation':32,'test':128,
                 'degraded_total':1440,'test_per_artifact':384,'camera_captured':0},
                 worst_combined=[{k:r[k] for k in ['sid','cer','selected','ocr_text']} for r in failures])
    dump(RES/'summary.json',summary)
    for g in groups:print(g['artifact'],g['method'],f"PSNR={g['psnr']:.2f} SSIM={g['ssim']:.3f} CER={g['cer']:.3f}")
    import scipy,skimage,PIL,pptx,fitz
    dump(ROOT/'environment.json',dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
        skimage=skimage.__version__,pillow=PIL.__version__,pptx=pptx.__version__,pymupdf=fitz.__version__,
        tesseract='5.5.0',ocr_model_sha256=hashlib.sha256((RUNTIME/'usr/share/tesseract-ocr/5/tessdata/eng.traineddata').read_bytes()).hexdigest(),
        workers=4,cpu_count=os.cpu_count(),platform=platform.platform()))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','tune','evaluate','public','summarize','all']);a=p.parse_args()
    for stage in ['prepare','tune','evaluate','public','summarize']:
        if a.stage in [stage,'all']:globals()[stage]()
