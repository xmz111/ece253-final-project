"""Generate report tables from saved results; does not run experiments."""
from pathlib import Path
import argparse, json
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
NAMES={'Input':'Input','MSRCR':'MSRCR','Gamma':'Gamma','DenoisedGamma':'Denoised gamma',
       'Wiener':'Wiener','RL':'Richardson--Lucy','EnhanceOnly':'Enhancement only',
       'EnhanceThenWiener':r'$E \rightarrow W$','WienerThenEnhance':r'$W \rightarrow E$',
       'EnhanceThenRL':r'$E \rightarrow RL$','RLThenEnhance':r'$RL \rightarrow E$',
       'MSRCRThenWiener':r'MSRCR $\rightarrow W$','ConfidenceOnly':'Mean confidence','OCRSelect':'Coverage score'}
METHODS={'low_light':['Input','MSRCR','Gamma','DenoisedGamma','ConfidenceOnly','OCRSelect'],
         'motion_blur':['Input','Wiener','RL','ConfidenceOnly','OCRSelect'],
         'combined':['Input','EnhanceOnly','EnhanceThenWiener','WienerThenEnhance','EnhanceThenRL','RLThenEnhance','MSRCRThenWiener','ConfidenceOnly','OCRSelect']}
ARTS={'low_light':'Low light','motion_blur':'Motion blur','combined':'Combined'}

def tab(headers,rows,spec):
    return '\\begin{tabular}{@{}'+spec+'@{}}\n\\toprule\n'+' & '.join(headers)+' \\\\\n\\midrule\n'+''.join(' & '.join(map(str,row))+' \\\\\n' for row in rows)+'\\bottomrule\n\\end{tabular}\n'

def main():
    p=argparse.ArgumentParser();p.add_argument('--results',type=Path,default=ROOT/'results');a=p.parse_args()
    res=a.results;s=json.loads((res/'summary.json').read_text());rr=json.loads((res/'rows.json').read_text());pub=json.loads((res/'public_rows.json').read_text())
    out=HERE/'tables';out.mkdir(exist_ok=True)
    g=lambda art,m:next(x for x in s['groups'] if x['artifact']==art and x['method']==m)
    for art,ms in METHODS.items():
        rows=[];best=min(ms,key=lambda m:g(art,m)['cer'])
        for m in ms:
            v=g(art,m);cer=f'{v["cer"]*100:.2f}'
            if m==best:cer='\\textbf{'+cer+'}'
            rows.append([NAMES[m],f'{v["psnr"]:.2f}',f'{v["ssim"]:.3f}',cer])
        (out/(art+'.tex')).write_text(tab(['Method','PSNR','SSIM','CER (\\%)'],rows,'lrrr'))
    rows=[]
    for r in s['tuning']['summary']:
        chosen=r['value']==s['tuning']['chosen'][r['method']]
        v=str(r['value']);v=('\\textbf{'+v+'}') if chosen else v
        rows.append([NAMES[r['method']],v,f'{r["cer"]*100:.3f}',f'{r["psnr"]:.2f}'])
    (out/'tuning.tex').write_text(tab(['Method','Setting','CER (\\%)','PSNR'],rows,'lrrr'))
    rows=[]
    for art in METHODS:
        for sev in ['mild','medium','severe']:
            vals=[next(x['cer'] for x in s['severity'] if x['artifact']==art and x['severity']==sev and x['method']==m)*100 for m in ['Input','ConfidenceOnly','OCRSelect']]
            rows.append([ARTS[art] if sev=='mild' else '',sev.title(),*[f'{x:.2f}' for x in vals]])
    (out/'severity.tex').write_text(tab(['Artifact','Level','Input','Mean','Coverage'],rows,'llrrr'))
    rows=[]
    for art in METHODS:
        for m in ['Input','ConfidenceOnly','OCRSelect']:
            v=g(art,m)
            rows.append([ARTS[art] if m=='Input' else '',NAMES[m],f'{v["cer"]*100:.2f}',f'{v["micro_cer"]*100:.2f}',f'{v["exact"]*100:.2f}'])
    (out/'text_measures.tex').write_text(tab(['Artifact','Method','Macro','Micro','Exact'],rows,'llrrr'))
    rows=[]
    for art in METHODS:
        for baseline in ['Input','ConfidenceOnly']:
            b=next(x for x in s['bootstrap'] if x['artifact']==art and x['comparison']=='OCRSelect minus '+baseline)
            rows.append([ARTS[art],NAMES[baseline],f'{b["mean"]*100:+.2f}',f'[{b["lo"]*100:+.2f}, {b["hi"]*100:+.2f}]'])
    (out/'bootstrap.tex').write_text(tab(['Artifact','Baseline','Diff.','95\\% interval'],rows,'llrr'))
    rows=[]
    for art in METHODS:
        for m in METHODS[art]:
            if m in ['Input','ConfidenceOnly']:continue
            v=g(art,m)
            rows.append([ARTS[art],NAMES[m],f'{v["seconds"]:.3f}'])
    (out/'runtime.tex').write_text(tab(['Artifact','Method','Seconds'],rows,'llr'))
    rows=[]
    for dataset,ms in [('GoPro author examples',['Input','Wiener','RL']),('GoPro + simulated low light',METHODS['combined'][:-2])]:
        for m in ms:
            ps=[x for x in pub if x['dataset']==dataset and x['method']==m]
            rows.append(['Blur' if dataset=='GoPro author examples' else 'Blur + low light',NAMES[m],f'{np.mean([x["psnr"] for x in ps]):.2f}',f'{np.mean([x["ssim"] for x in ps]):.3f}'])
    (out/'public.tex').write_text(tab(['Setting','Method','PSNR','SSIM'],rows,'llrr'))
    rows=[]
    for art in METHODS:
        for m in ['ConfidenceOnly','OCRSelect']:
            choices=g(art,m)['choices']
            for candidate,n in choices.items():rows.append([ARTS[art],NAMES[m],NAMES[candidate],str(n)])
    (out/'choices.tex').write_text(tab(['Artifact','Selection rule','Chosen candidate','Count'],rows,'lllr'))
    macros=[]
    prefix={'low_light':'Low','motion_blur':'Blur','combined':'Joint'}
    for art in METHODS:
        for m,key in [('Input','Input'),('ConfidenceOnly','Mean'),('OCRSelect','Coverage')]:
            macros.append('\\newcommand{\\'+prefix[art]+key+'}{'+f'{g(art,m)["cer"]*100:.2f}'+'}')
        bm=min(METHODS[art],key=lambda m:g(art,m)['cer'])
        macros.append('\\newcommand{\\'+prefix[art]+'Best}{'+NAMES[bm]+'}')
    macros += ['\\newcommand{\\CleanCER}{'+f'{s["clean_cer"]*100:.2f}'+'}',
               '\\newcommand{\\GammaValue}{'+str(s['tuning']['chosen']['Gamma'])+'}',
               '\\newcommand{\\WienerValue}{'+str(s['tuning']['chosen']['Wiener'])+'}',
               '\\newcommand{\\RLValue}{'+str(int(s['tuning']['chosen']['RL']))+'}']
    (out/'values.tex').write_text('\n'.join(macros)+'\n')
    settings=json.loads((HERE/'settings.json').read_text())
    contributions=settings.get('contributions')
    if contributions:
        assert set(contributions)=={'Zanyi Wang','Max Huang'} and sum(contributions.values())==100
        text=tab(['Member','Contribution'],[[name,f'{value}\\%'] for name,value in contributions.items()],'lr')
    else:text='\\textbf{Contribution percentages are awaiting the authors\' allocation.}'
    (out/'contributions.tex').write_text(text)
    github=settings.get('github_url')
    link=('The project repository is available at\n\\begin{center}\\url{'+github+'}\\end{center}') if github else '\\textbf{The reproducibility package is prepared locally; its published GitHub URL must be added before submission.}'
    (out/'github_link.tex').write_text(link+'\n')
    missing=[]
    if not contributions:missing.append('team contribution percentages')
    if not github:missing.append('published GitHub URL')
    notice=('\\begin{center}\\small\\textbf{Before submission: add the '+' and the '.join(missing)+'.}\\end{center}\n') if missing else ''
    (out/'submission_notice.tex').write_text(notice)
    (HERE/'build_manifest.json').write_text(json.dumps({'results_directory':str(res),'contributions_confirmed':bool(contributions),'github_url':settings['github_url'],'parser_version':2 if res==ROOT/'results' else 'old draft only'},indent=2))
    print('Generated report tables from',res)

if __name__=='__main__':main()
