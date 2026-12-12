from pathlib import Path
import csv,json,hashlib,statistics,sys
import numpy as np
from PIL import Image
import os
root=Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0,str(root.parent/'final_project'))
import run_final as f
rows=list(csv.DictReader(open(root/'results.csv')))
def export(file,records):
 with open(file,'w',newline='') as out:
  w=csv.DictWriter(out,fieldnames=records[0]);w.writeheader();w.writerows(records)
digests=set()
for r in rows:
 name=r['id']+'_'+r['selected']+'.png'
 im=np.asarray(Image.open(root/'lines'/name))
 key=hashlib.sha256(im.tobytes()+str(im.shape).encode()).hexdigest()
 data=json.loads((root/'logs/ocr_cache'/(key+'.json')).read_text())
 assert data['text']==r['ocr']
 d=f.edit_distance(f.norm(r['target']),f.norm(r['ocr']))
 assert int(r['errors'])==d and float(r['cer'])==d/len(f.norm(r['target']))
 r.update(cer_percent=round(100*float(r['cer']),5),normalized_target=f.norm(r['target']),normalized_ocr=f.norm(r['ocr']),image_file='lines/'+name,log_file='logs/ocr_cache/'+key+'.json',tsv_file='tsv/'+key+'.tsv')
 (root/'tsv').mkdir(exist_ok=True)
 (root/r['tsv_file']).write_text(data['raw_tsv'])
 digests.add(key)
assert len(digests)==len(list((root/'logs/ocr_cache').glob('*.json')))
export('Camera_Raw_Results.csv',rows)
print(len(rows),len(digests))
a=[]
for split in ['development','test']:
 subset=[r for r in rows if r['split']==split]
 for m in dict.fromkeys(r['method'] for r in subset):
  for group in ['overall','product','condition']:
   for label in (['All'] if group=='overall' else dict.fromkeys(r[group] for r in subset)):
    g=[r for r in subset if r['method']==m and (label=='All' or r[group]==label)]
    a.append(dict(split=split,method=m,group=group,subset=label,n=len(g),mean_CER_percent=round(statistics.mean(float(r['cer']) for r in g)*100,2),exact=sum(int(r['exact']) for r in g)))
export('summary.csv',a)
b=[]
for i in dict.fromkeys(r['id'] for r in rows):
 x={r['method']:r for r in rows if r['id']==i}
 t=x['Input']
 item={k:t[k] for k in ['split','id','product','condition','target']}
 for m in ['Input','Mean','Coverage','Fallback']:
  for k in ['selected','ocr','cer_percent','exact']:item[m+'_'+k]=x[m][k]
  item[m+'_edits_saved']=int(t['errors'])-int(x[m]['errors'])
 b.append(item)
export('paired_changes.csv',b)
