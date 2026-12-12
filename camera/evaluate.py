from pathlib import Path
import os,sys,shutil,csv
os.environ['OMP_THREAD_LIMIT']='1'
os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0,str(Path('../final_project').resolve()))
import run_final as f
from PIL import Image
import numpy as np
f.RES=Path('logs')
f.BIN=Path(shutil.which('tesseract'))
f.ENV=dict(os.environ)
params=f.read(f.ROOT/'results/tuning.json')['chosen']
items=[
('Cocoa','Nutrition Facts',[(1920,398,791,688,842),(1923,403,778,685,827),(1925,463,714,755,765),(1927,572,799,811,841)]),
('Noodles','With Shrimp',[(1928,493,977,953,1035),(1930,504,947,968,1008),(1942,518,883,969,944),(1943,445,808,895,862)]),
('Pepper','Coarse Ground',[(1950,514,818,908,896),(1956,514,752,911,824),(1960,597,859,956,934),(1965,704,858,1067,935)]),
('Box','Smart Mobile, Smooth Life',[(1969,518,967,979,1033),(1971,510,969,956,1035),(1977,549,973,979,1041),(1981,511,986,929,1050)]),
('Case','Sony Honda Mobility',[(1982,611,1041,937,1097),(1994,677,961,1002,1016),(2002,583,1041,919,1097),(2034,649,1045,950,1096)])]
items += [('Leads', 'GOLD LEADS', [(2176, 752, 894, 1040, 951), (2179, 771, 909, 1065, 971), (2184, 743, 935, 1027, 995), (2187, 680, 924, 955, 978)]), ('AirTag', 'AirTag', [(2188, 659, 726, 881, 825), (2190, 666, 713, 888, 811), (2197, 637, 769, 845, 864), (2200, 580, 741, 794, 838)]), ('Wipes', '75% Alcohol Wipes', [(2202, 485, 915, 971, 1004), (2205, 492, 935, 988, 1022), (2215, 505, 950, 993, 1039), (2216, 562, 951, 1067, 1044)]), ('Bottle', 'Claritin', [(2235, 619, 960, 866, 1033), (2238, 561, 985, 791, 1054), (2243, 607, 968, 824, 1035), (2246, 701, 977, 935, 1046)]), ('Sunstick', 'Airy sunstick', [(2268, 601, 980, 861, 1051), (2274, 652, 983, 917, 1049), (2282, 600, 933, 861, 991), (2285, 668, 975, 935, 1037)])]
conds=['Bright','Blur','Dim','Both']
def run(t):
    product,truth,j,(i,*box)=t
    im=Image.open(f'photos/IMG_{i}.webp' if i<=2034 else f'photos/IMG_{i}.png').convert('RGB')
    assert im.size==(1536,2048)
    x=f.pilot.as_float(im.crop(box))
    _,s=f.pilot.blind_candidate(x,params['Wiener'])
    k=f.pilot.motion_kernel(s['length'],s['angle'])
    outs,_=f.candidates(x,k,'combined',params)
    # Predict polarity from side margins before recognition.
    invert=np.concatenate([x[:,:8],x[:,-8:]],axis=1).mean()<0.5
    outs['Polarity']=1-x if invert else x
    infos={name:f.ocr(y) for name,y in outs.items()}
    for name,y in outs.items():
        f.pilot.save(y,Path('lines')/f'{i}_{name}.png')
    choices={name:name for name in outs}
    for name,key in [('Mean','confidence'),('Coverage','confidence_mass')]:
        choices[name]=max(list(outs)[:-1],key=lambda n:infos[n][key])
    choices['Fallback']='Input' if infos['Input']['characters'] else choices['Mean']
    rows=[]
    for name,pick in choices.items():
        v=infos[pick]
        d=f.edit_distance(f.norm(truth),v['normalized'])
        rows.append(dict(split="development" if i<=2034 else "test",id=i,product=product,condition=conds[j],box=str(box),target=truth,method=name,selected=pick,ocr=v['text'],confidence=v['confidence'],mass=v['confidence_mass'],errors=d,cer=d/len(f.norm(truth)),exact=int(d==0),length=s['length'],angle=s['angle'],invert=bool(invert)))
    return rows
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as ex:
        rows=sum(ex.map(run,[(p,t,j,b) for p,t,boxes in items for j,b in enumerate(boxes)]),[])
    with open('results.csv','w') as h:
        w=csv.DictWriter(h,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print('Saved',len(rows),'records. Run summarize.py for split results.')
