"""Publication figures made only from recorded experiment outputs."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parent
RES=ROOT/'results';FIG=ROOT/'figures';FIG.mkdir(exist_ok=True)
LABELS={'Input':'Input','MSRCR':'MSRCR','Gamma':'Gamma','DenoisedGamma':'Denoised gamma',
 'Wiener':'Wiener','RL':'Richardson–Lucy','EnhanceOnly':'Enhancement only',
 'EnhanceThenWiener':'Enhance → Wiener','WienerThenEnhance':'Wiener → enhance',
 'EnhanceThenRL':'Enhance → RL','RLThenEnhance':'RL → enhance',
 'MSRCRThenWiener':'MSRCR → Wiener','OCRSelect':'Coverage score','ConfidenceOnly':'Mean-confidence score'}
COLORS={'Input':'#777f8a','MSRCR':'#b05f37','Gamma':'#7599b7','DenoisedGamma':'#2c7d7a',
 'Wiener':'#c57442','RL':'#4c8198','OCRSelect':'#3158e8','ConfidenceOnly':'#b596bd'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
 'axes.spines.right':False,'axes.labelcolor':'#152033','text.color':'#152033',
 'axes.titleweight':'bold','figure.facecolor':'white','savefig.facecolor':'white'})

def load(p):return json.loads(p.read_text())
def outpath(rows,art,method,sid='062_medium'):
    r=next(r for r in rows if r['sid']==sid and r['artifact']==art and r['method']==method)
    return ROOT/r['image'],r

def panel(items,name,ncols=4,crop=None):
    nrows=int(np.ceil(len(items)/ncols))
    fig,axes=plt.subplots(nrows,ncols,figsize=(3.15*ncols,2.4*nrows),squeeze=False)
    for ax in axes.flat:ax.axis('off')
    for ax,(path,title) in zip(axes.flat,items):
        im=Image.open(path)
        if crop:im=im.crop(crop)
        ax.imshow(im);ax.set_title(title,fontsize=10,pad=7)
    fig.subplots_adjust(left=.01,right=.99,top=.9,bottom=.02,wspace=.07,hspace=.3)
    fig.savefig(FIG/(name+'.png'),dpi=180,bbox_inches='tight');plt.close(fig)

def main():
    rows=load(RES/'rows.json');s=load(RES/'summary.json')
    for art,methods in [('low_light',['Input','MSRCR','DenoisedGamma','ConfidenceOnly','OCRSelect']),
                        ('motion_blur',['Input','Wiener','RL','ConfidenceOnly','OCRSelect']),
                        ('combined',['Input','EnhanceThenWiener','WienerThenEnhance','ConfidenceOnly','OCRSelect'])]:
        items=[]
        for m in methods:
            p,r=outpath(rows,art,m)
            items.append((p,f'{LABELS[m]}\nCER {100*r["cer"]:.1f}%'))
        panel(items,art,ncols=5,crop=(30,55,485,325))
    items=[]
    for sev in ['mild','medium','severe']:
        items.append((ROOT/'data/original/062.png',f'{sev.title()}: clean'))
        for art,title in [('low_light','Low light'),('motion_blur','Motion blur'),('combined','Combined')]:
            items.append((ROOT/f'data/{art}/062_{sev}.png',title))
    panel(items,'degradations',ncols=4)
    items=[]
    for m in ['Input','MSRCR','Gamma','DenoisedGamma']:
        items.append((RES/'public/public_lol_1'/f'{m}.png',LABELS[m]))
    panel(items,'public_low',ncols=4)
    items=[]
    for m in ['Input','Wiener','RL','Reference']:
        items.append((RES/'public/Flower'/f'{m}.png',LABELS.get(m,m)))
    panel(items,'public_blur',ncols=4)
    # Severity chart: all 128 sources, no image selection.
    fig,axes=plt.subplots(1,3,figsize=(12,3.2))
    methods={'low_light':['Input','DenoisedGamma','ConfidenceOnly','OCRSelect'],
             'motion_blur':['Input','Wiener','ConfidenceOnly','OCRSelect'],
             'combined':['Input','EnhanceThenWiener','ConfidenceOnly','OCRSelect']}
    for ax,art,title in zip(axes,['low_light','motion_blur','combined'],['Low light','Motion blur','Combined']):
        for j,m in enumerate(methods[art]):
            yy=[next(v['cer'] for v in s['severity'] if v['artifact']==art and v['method']==m and v['severity']==sev)*100 for sev in ['mild','medium','severe']]
            ax.plot(range(3),yy,'o-',label=LABELS[m],color=COLORS.get(m,['#777f8a','#c57442','#4c8198','#3158e8'][j]),lw=2,ms=4)
        ax.set_xticks(range(3),['Mild','Medium','Severe']);ax.set_ylim(bottom=0);ax.set_title(title);ax.grid(axis='y',alpha=.18);ax.legend(fontsize=7,loc='upper left')
    axes[0].set_ylabel('Character error rate (%) ↓')
    fig.tight_layout();fig.savefig(FIG/'severity.png',dpi=180,bbox_inches='tight');plt.close(fig)
    # End-to-end restoration + OCR logic. All labels describe actual code.
    fig,ax=plt.subplots(figsize=(11,1.8));ax.set_xlim(0,11);ax.set_ylim(0,1.8);ax.axis('off')
    labels=['Degraded\nimage','Classical\ncandidates','Tesseract\ntext + confidence','Score recognized\ncharacters','Select image\nand OCR text']
    for j,label in enumerate(labels):
        x=j*2.2
        ax.add_patch(plt.Rectangle((x,.45),1.9,.95,facecolor='#e7ecff' if j==3 else '#f0f1f3',edgecolor='#d4d7df',lw=1))
        ax.text(x+.95,.925,label,ha='center',va='center',fontsize=11)
        if j<4:ax.annotate('',xy=(x+2.17,.925),xytext=(x+1.93,.925),arrowprops={'arrowstyle':'->','color':'#606775'})
    fig.savefig(FIG/'pipeline.png',dpi=180,bbox_inches='tight');plt.close(fig)

if __name__=='__main__':main()
