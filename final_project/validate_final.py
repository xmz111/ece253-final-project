"""Independent checks of the data split, saved-image metrics and deliverables."""
from pathlib import Path
import csv, hashlib, json, re, sys, zipfile
import numpy as np
import fitz
from PIL import Image
from pptx import Presentation
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

ROOT=Path(__file__).resolve().parent;OUT=ROOT.parent/'Final_Submission'
def load(p):return json.loads(p.read_text())
def normalized(s):return re.sub('[^A-Z0-9]','',s.upper())
def distance(a,b):
    # Independent full-matrix edit distance, used only for a few audit samples.
    d=np.zeros((len(a)+1,len(b)+1),dtype=int)
    d[:,0]=np.arange(len(a)+1);d[0,:]=np.arange(len(b)+1)
    for i in range(1,len(a)+1):
        for j in range(1,len(b)+1):d[i,j]=min(d[i-1,j]+1,d[i,j-1]+1,d[i-1,j-1]+(a[i-1]!=b[j-1]))
    return int(d[-1,-1])

def main():
    m=load(ROOT/'data/manifest.json');rows=load(ROOT/'results/rows.json');s=load(ROOT/'results/summary.json')
    assert len(m)==160
    val={r['id'] for r in m if r['split']=='validation'};test={r['id'] for r in m if r['split']=='test'}
    assert len(val)==32 and len(test)==128 and not val&test
    assert not (val|test)&set(range(30))
    assert len({r['image_sha256'] for r in m})==160
    assert {r['id'] for r in rows}==test
    assert len(rows)==384*(6+5+9),len(rows)
    with (ROOT/'results/metrics.csv').open() as f:cr=list(csv.DictReader(f))
    assert len(cr)==len(rows)
    raw_ocr_checks=0
    for path in (ROOT/'results/ocr_cache').glob('*.json'):
        cached=load(path);assert cached['parser_version']==2,path
        independent=[]
        for line in cached['raw_tsv'].splitlines()[1:]:
            fields=line.split('\t',11)
            if len(fields)==12 and fields[0]=='5' and fields[11].strip():
                independent.append({'text':fields[11],'confidence':max(0.,float(fields[10]))})
        assert independent==cached['words'],path
        assert all('\n' not in w['text'] and '\t' not in w['text'] for w in cached['words']),path
        mass=sum(len(normalized(w['text']))*w['confidence']/100 for w in independent)
        count=sum(len(normalized(w['text'])) for w in independent)
        assert abs(mass-cached['confidence_mass'])<1e-10
        assert abs(mass/max(count,1)-cached['confidence'])<1e-10
        raw_ocr_checks+=1
    for group in s['groups']:
        rs=[r for r in rows if (r['artifact'],r['method'])==(group['artifact'],group['method'])]
        assert len(rs)==384 and len({r['id'] for r in rs})==128
        for metric in ['psnr','ssim','cer']:
            assert abs(float(np.mean([r[metric] for r in rs]))-group[metric])<1e-10
    checks=[]
    for art,method,sid in [('low_light','MSRCR','062_medium'),('motion_blur','Wiener','062_medium'),
        ('combined','OCRSelect','062_medium'),('combined','RLThenEnhance','189_severe')]:
        r=next(r for r in rows if (r['artifact'],r['method'],r['sid'])==(art,method,sid))
        a=np.array(Image.open(ROOT/f'data/original/{r["id"]:03d}.png')).astype(float)/255
        b=np.array(Image.open(ROOT/r['image'])).astype(float)/255
        a=a[16:-16,16:-16];b=b[16:-16,16:-16]
        ps=peak_signal_noise_ratio(a,b,data_range=1)
        ss=structural_similarity(a,b,data_range=1,channel_axis=-1,gaussian_weights=True,sigma=1.5,use_sample_covariance=False)
        gt=normalized(' '.join(next(x['strings'] for x in m if x['id']==r['id'])))
        assert abs(ps-r['psnr'])<1e-8 and abs(ss-r['ssim'])<1e-8
        assert distance(gt,normalized(r['ocr_text']))==r['errors']
        checks.append(dict(artifact=art,method=method,sid=sid,psnr=float(ps),ssim=float(ss),cer=r['cer']))
    # Recreate every selection solely from the stored candidate OCR output.
    for art in ['low_light','motion_blur','combined']:
        for sid in sorted({r['sid'] for r in rows}):
            rs=[r for r in rows if r['artifact']==art and r['sid']==sid]
            candidates=[r for r in rs if r['method'] not in ['OCRSelect','ConfidenceOnly']]
            for method,key in [('OCRSelect','ocr_mass'),('ConfidenceOnly','ocr_confidence')]:
                chosen=next(r for r in rs if r['method']==method)
                assert chosen[key]==max(r[key] for r in candidates)
                source=next(r for r in candidates if r['method']==chosen['selected'])
                for key in ['image','cer','psnr','ssim']:assert source[key]==chosen[key]
    pages={};bounds=[];textall={}
    for fn in ['Final_Presentation.pdf','Final_Report.pdf','Speaker_Notes.pdf']:
        doc=fitz.open(OUT/fn);pages[fn]=len(doc);textall[fn]='\n'.join(p.get_text() for p in doc)
        for i,p in enumerate(doc):
            for b in p.get_text('dict')['blocks']:
                if b['type']!=0:continue
                for line in b['lines']:
                    for sp in line['spans']:
                        rect=fitz.Rect(sp['bbox'])
                        if not (p.rect+(-.5,-.5,.5,.5)).contains(rect):bounds.append(dict(file=fn,page=i+1,text=sp['text']))
        assert not any(t in textall[fn] for t in ['TBD','TODO','PLACEHOLDER'])
    assert pages['Final_Presentation.pdf']==8
    assert pages['Final_Report.pdf']>=8
    assert not bounds,bounds
    assert 'Project Update' not in textall['Final_Presentation.pdf']
    report=textall['Final_Report.pdf'].lower()
    assert all(x in report for x in ['references','team member contribution','physical-camera','github.com/xmz111/ece253-final-project'])
    assert 'awaiting' not in report
    settings=load(ROOT/'report_icassp/settings.json')
    assert settings['contributions'] and sum(settings['contributions'].values())==100
    for name,value in settings['contributions'].items():
        assert name.lower() in report and f'{value}%' in report
    for name,meta in load(ROOT/'report_icassp/template_provenance.json').items():
        assert hashlib.sha256((ROOT/'report_icassp'/name).read_bytes()).hexdigest()==meta['sha256']
    prs=Presentation(OUT/'Final_Presentation.pptx');assert len(prs.slides)==8
    assert all(sl.notes_slide.notes_text_frame.text.strip() for sl in prs.slides)
    with zipfile.ZipFile(OUT/'Final_Presentation.pptx') as z:
        fonts=[p for p in z.namelist() if p.startswith('ppt/fonts/')];assert len(fonts)==4
    script=load(ROOT/'speaker_script.json');assert sum(r['seconds'] for r in script)==480
    result=dict(source_split={'validation':32,'test':128,'overlap':0},test_rows=len(rows),
        saved_image_metric_checks=checks,selector_choices_verified=2304,raw_ocr_outputs_checked=raw_ocr_checks,pdf_pages=pages,pdf_text_outside_page=bounds,
        pptx_slides=8,pptx_embedded_font_parts=len(fonts),speaker_notes_embedded=True,
        script_target_seconds=480,script_words=sum(len(re.findall(r"\b[\w'-]+\b",r['text'])) for r in script),
        limitations=['No physical-camera acquisition','No full public benchmark','Known synthetic PSFs',
                     'No frozen image editor or CGR inference','PPTX geometry and notes checked; PDF previews visually inspected separately'])
    (ROOT/'validation.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
