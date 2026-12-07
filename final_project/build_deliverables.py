#!/usr/bin/env python3
"""Build the final English deck and rehearsal notes; the report uses report_icassp/report.tex."""
from pathlib import Path
import json, sys, re, shutil
from xml.sax.saxutils import escape
import numpy as np
import fitz
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RImage, PageBreak, KeepTogether
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_CENTER

ROOT=Path(__file__).resolve().parent;OLD=ROOT.parent/'project_update'
OUT=ROOT.parent/'Final_Submission';OUT.mkdir(exist_ok=True)
FIG=ROOT/'figures';RES=ROOT/'results'
sys.path.insert(0,str(OLD))
from deck_canvas import Deck, FONT_REG, FONT_BOLD, FONT_TITLE, FONT_LABEL, NAVY, TEAL, ORANGE, MUTED, WHITE, LINE
from embed_pptx_fonts import embed_fonts
from make_figures import LABELS

S=json.loads((RES/'summary.json').read_text())
ROWS=json.loads((RES/'rows.json').read_text())
PUBLIC=json.loads((RES/'public_rows.json').read_text())
PARAMS=S['tuning']['chosen']
TITLE='Low-Light Enhancement and Motion Deblurring for Text Recognition'
SHORT={'Input':'Input','MSRCR':'MSRCR','Gamma':'Gamma','DenoisedGamma':'Denoised gamma',
 'Wiener':'Wiener','RL':'Richardson-Lucy','EnhanceOnly':'Enhancement only',
 'EnhanceThenWiener':'Enhance then Wiener','WienerThenEnhance':'Wiener then enhance',
 'EnhanceThenRL':'Enhance then RL','RLThenEnhance':'RL then enhance',
 'MSRCRThenWiener':'MSRCR then Wiener','OCRSelect':'Coverage selection',
 'ConfidenceOnly':'Mean-confidence selection'}

def g(art,method):return next(r for r in S['groups'] if r['artifact']==art and r['method']==method)
def pct(x):return f'{100*x:.1f}'
def row(art,method,sid='062_medium'):return next(r for r in ROWS if r['artifact']==art and r['method']==method and r['sid']==sid)
def best(art):return min([r for r in S['groups'] if r['artifact']==art],key=lambda r:r['cer'])
def ci(art,base):return next(x for x in S['bootstrap'] if x['artifact']==art and x['comparison']=='OCRSelect minus '+base)
def public_mean(dataset,method,key):return float(np.mean([r[key] for r in PUBLIC if r['dataset']==dataset and r['method']==method]))
def metric_rows(art,methods):
    return [[SHORT[m],f'{g(art,m)["psnr"]:.2f}',f'{g(art,m)["ssim"]:.3f}',pct(g(art,m)['cer'])] for m in methods]

for name,path in [('Body',FONT_REG),('BodyBold',FONT_BOLD),('Condensed',FONT_TITLE),('Mono',FONT_LABEL)]:
    pdfmetrics.registerFont(TTFont(name,str(path)))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='BodyBold',italic='Body',boldItalic='BodyBold')
styles=getSampleStyleSheet()
styles.add(ParagraphStyle('BodyFinal',fontName='Body',fontSize=9.7,leading=12.6,spaceAfter=6,textColor=colors.HexColor('#152033')))
styles.add(ParagraphStyle('SmallFinal',parent=styles['BodyFinal'],fontSize=8.8,leading=10.6,spaceAfter=5))
styles.add(ParagraphStyle('CaptionFinal',parent=styles['BodyFinal'],fontSize=8.3,leading=10.2,textColor=colors.HexColor('#606775'),spaceAfter=7))
styles.add(ParagraphStyle('H1Final',fontName='Condensed',fontSize=23,leading=25,spaceAfter=12,textColor=colors.HexColor('#152033')))
styles.add(ParagraphStyle('H2Final',fontName='BodyBold',fontSize=12,leading=15,spaceBefore=5,spaceAfter=7,textColor=colors.HexColor('#3158e8')))
styles.add(ParagraphStyle('TitleFinal',fontName='Condensed',fontSize=29,leading=31,spaceAfter=12,textColor=colors.HexColor('#152033')))
styles.add(ParagraphStyle('EquationFinal',parent=styles['BodyFinal'],fontName='Mono',fontSize=9.4,leading=13,leftIndent=13,spaceBefore=2,spaceAfter=9))

def P(s,style='BodyFinal'):return Paragraph(s,styles[style])
def img(path,width=512,maxheight=None):
    im=Image.open(path);h=width*im.height/im.width
    if maxheight and h>maxheight:width*=maxheight/h;h=maxheight
    return RImage(str(path),width=width,height=h)

def table(head,body,widths,fontsize=9.3):
    data=[[P(escape(str(c)),'SmallFinal') for c in head]]+[[P(escape(str(c)),'SmallFinal') for c in r] for r in body]
    t=Table(data,colWidths=widths,hAlign='LEFT',repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e7ecff')),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f5f3')]),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),
        ('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),4),
        ('BOTTOMPADDING',(0,0),(-1,-1),3),('LINEBELOW',(0,0),(-1,0),.5,colors.HexColor('#cbd3ee'))]))
    return t

def page_footer(c,doc):
    w,h=doc.pagesize;c.setStrokeColor(colors.HexColor('#d7d5d0'));c.line(50,43,w-50,43)
    c.setFont('Body',8);c.setFillColor(colors.HexColor('#606775'))
    c.drawString(50,29,'ECE 253  /  Wang & Huang  /  Final project  /  December 2026')
    c.drawRightString(w-50,29,str(doc.page))

def footer(s,n,source=''):
    s.line(42,507,876,'344158' if s.dark else LINE)
    s.text(42,517,360,'ECE 253 / FINAL PROJECT',size=8,role='label',color='A2AEC1' if s.dark else MUTED)
    if source:s.text(430,518,425,source,size=9,color='A2AEC1' if s.dark else MUTED)
    s.text(889,513,30,f'{n:02d}',size=13,role='label',color='A3B5FF' if s.dark else TEAL)

def slide_table(s,x,y,width,art,methods):
    widths=[width*.49,width*.17,width*.16,width*.18]
    xx=np.cumsum([x]+widths[:-1]).tolist()
    headers=['Method','PSNR','SSIM','CER %']
    for a,w,h in zip(xx,widths,headers):s.rect(a,y,w,28,NAVY);s.text(a+8,y+7,w-14,h,size=12,bold=True,color=WHITE)
    winner=best(art)['method']
    for j,m in enumerate(methods):
        yy=y+28+j*31;v=g(art,m);vals=[SHORT[m],f'{v["psnr"]:.2f}',f'{v["ssim"]:.3f}',pct(v['cer'])]
        for a,w,t in zip(xx,widths,vals):
            s.rect(a,yy,w,31,'E7ECFF' if m==winner else ('FFFFFF' if j%2==0 else 'F0EEE8'))
            s.text(a+8,yy+7,w-14,t,size=12.5,bold=m==winner,color=TEAL if m==winner else NAVY)

def speech():
    return [
    dict(title='Project introduction',speaker='Zanyi Wang',seconds=30,text=
      "Hi everyone. I'm Zanyi, and this is Max. We worked on low-light enhancement and motion deblurring for images containing text. We used receipts, labels, and menus because we could check whether the letters and numbers were read correctly after processing. I'll explain the setup and low-light results. Max will go through motion blur and the images with both problems."),
    dict(title='Methods and evaluation',speaker='Zanyi Wang',seconds=55,text=
      "We measured PSNR and SSIM against the clean image, and character error rate against the correct text. Character error counts missing, extra, and incorrect characters. A lower value means fewer reading errors. This diagram shows how we choose a result. We run several methods on the same input, then let Tesseract read each output. We also include the original input, in case processing makes it worse. The first selection rule uses mean OCR confidence, weighted by character count. The second uses the total instead of the mean. We call that coverage selection because it gives a higher score when more text is found. Neither rule sees the correct answer when choosing an image."),
    dict(title='Dataset',speaker='Zanyi Wang',seconds=60,text=
      "We generated one hundred and sixty original images. They contain different receipt items, labels, prices, and menu text. Thirty-two images were used to choose the parameters. The other one hundred and twenty-eight were used for testing. For each original, we made three levels of low light, three levels of blur, and three levels with both. This gives three hundred and eighty-four test images for each setting. All versions of one original stay in the same split. We also used three LOL images and two GoPro pairs as small checks on public data. We did not finish the camera collection, so our own dataset is computer-generated. The result figures show the first test image at medium severity."),
    dict(title='Low-light results',speaker='Zanyi Wang',seconds=70,text=
      f"Here we compared MSRCR, gamma correction, and gamma with a small Gaussian denoising step. The gamma exponent was {PARAMS['Gamma']}. The last column is character error rate. The input has {pct(g('low_light','Input')['cer'])} percent error. Mean-confidence selection gives {pct(g('low_light','ConfidenceOnly')['cer'])} percent, and coverage selection gives {pct(g('low_light','OCRSelect')['cer'])} percent. The lowest mean is {SHORT[best('low_light')['method']]} at {pct(best('low_light')['cer'])} percent. There is also a difference between the gamma methods. Denoising raises PSNR, but its character error is {pct(g('low_light','DenoisedGamma')['cer'])} percent, compared with {pct(g('low_light','Gamma')['cer'])} percent without denoising. So smoothing noise did not improve reading in this test. The images below are the same crop after each method. Even on clean images, OCR makes about {pct(S['clean_cer'])} percent error. Max will cover blur next."),
    dict(title='Motion-blur results',speaker='Max Huang',seconds=70,text=
      f"For motion blur, we used Wiener filtering and Richardson-Lucy. Both use a kernel that describes how the image was blurred. Wiener applies a regularized inverse filter. Richardson-Lucy updates the image repeatedly; we used {int(PARAMS['RL'])} iterations, chosen on validation data. The table uses the true kernel from our simulator. The input character error is {pct(g('motion_blur','Input')['cer'])} percent. The lowest average here is {pct(best('motion_blur')['cer'])} percent with {SHORT[best('motion_blur')['method']]}. Wiener gives fewer reading errors than Richardson-Lucy on average, although Richardson-Lucy has higher SSIM. Below is a GoPro example where we had to estimate the kernel. You can see extra edges around the flowers after processing. Our kernel search uses sharpness, so it can favor this ringing. On both GoPro pairs, restoration gave worse average PSNR and SSIM than the inputs."),
    dict(title='Combined-artifact results',speaker='Max Huang',seconds=90,text=
      f"For this test, we blurred the image first, then made it darker and added noise. We compared enhancement before deblurring with enhancement after deblurring. E here means denoising followed by gamma correction. The order changes the result because gamma also changes the noise that the deblurring method receives. For example, enhancement followed by Richardson-Lucy gives {pct(g('combined','EnhanceThenRL')['cer'])} percent character error. Reversing that order gives {pct(g('combined','RLThenEnhance')['cer'])} percent. Enhancement followed by Richardson-Lucy was the best fixed pipeline in this test. Choosing separately for each image using mean confidence gives {pct(g('combined','ConfidenceOnly')['cer'])} percent, which is only a little better. The unprocessed input gives {pct(g('combined','Input')['cer'])} percent. In the images below, some strokes become clearer, but others are still missing or distorted. This remains a difficult case even after processing. The coverage rule gives {pct(g('combined','OCRSelect')['cer'])} percent, so it is again worse than mean confidence."),
    dict(title='Results by severity',speaker='Max Huang',seconds=65,text=
      f"These plots separate the results by severity. Both selection rules see the same processed images. The difference is whether we divide total confidence by the number of characters. Without that division, a longer output can receive a higher score. This can help when OCR otherwise finds only a few words, but it can also reward extra, incorrect characters. The combined error rates are {pct(g('combined','ConfidenceOnly')['cer'])} percent for mean confidence and {pct(g('combined','OCRSelect')['cer'])} percent for coverage. Neither rule directly checks the correct answer. The report also includes exact-match rates and bootstrap comparisons, so the conclusions do not rely on one average alone. We have only tested three generated layout families and one OCR engine. Camera images and more varied text are still needed."),
    dict(title='Conclusion and responsibilities',speaker='Max Huang',seconds=40,text=
      "These are the input errors and lowest average errors among the methods we tested. The selection rules can improve reading, but the preferred score depends on the artifact. For the combined case, enhancement followed by Richardson-Lucy was the best fixed order. We would next collect camera images and improve kernel estimation. The editing model from our proposal was not implemented. Zanyi covers low light, I cover motion blur, and we share the combined tests and report. Thank you."),
    ]

def build_deck():
    d=Deck();sp=speech()
    d.ppt.core_properties.title=TITLE;d.ppt.core_properties.subject='Final project: measured restoration and OCR results'
    s=d.slide()
    s.text(42,35,800,'ECE 253 · Final project',size=16,color=MUTED)
    s.text(42,94,870,'Low-Light Enhancement\nand Motion Deblurring',size=48,bold=True,role='title',lh=1.1)
    s.text(43,216,870,'Evaluation with text recognition',size=25,color=MUTED)
    s.text(44,271,820,'Zanyi Wang  ·  Max Huang',size=22,bold=True)
    s.text(44,310,820,'Team Wang & Huang  |  December 2026',size=14,color=MUTED)
    for x,art,label in [(44,'low_light','Low light'),(343,'motion_blur','Motion blur'),(642,'combined','Both')]:
        s.image(ROOT/f'data/{art}/062_medium.png',x,361,165,116,fill='F7F4ED');s.text(x+177,406,110,label,size=16)
    footer(s,1)
    s=d.slide('Methods and evaluation','02 / Project setup')
    s.text(42,110,870,'We compare the restored image and the text read by Tesseract.',size=22)
    for x,title,sub in [(42,'PSNR + SSIM','Image similarity to the clean reference'),(493,'Character error rate','End-to-end OCR accuracy; lower is better')]:
        s.rect(x,164,425,96);s.text(x+17,179,391,title,size=22,bold=True);s.text(x+17,216,391,sub,size=14,color=MUTED)
    s.image(FIG/'pipeline.png',42,284,876,133,fill='F7F4ED')
    s.text(42,438,876,'Mean confidence = sum(c × n) / sum(n)   |   Coverage = sum(c × n)',size=18,color=TEAL,bold=True)
    s.text(42,472,876,'c = word confidence; n = alphanumeric characters. Selection uses no ground-truth text.',size=13,color=MUTED)
    footer(s,2,'Tesseract 5.5.0 · fixed English OCR')
    s=d.slide('Dataset','03 / Experiment setup')
    xcols=[42,274,622];ws=[232,348,296]
    for x,w,label in zip(xcols,ws,['Data','Current experiment','Role']):s.rect(x,112,w,32,NAVY);s.text(x+12,120,w-24,label,size=13,bold=True,color=WHITE)
    data=[('160 generated originals','32 validation + 128 test','Known reference + text'),('Three artifact settings','Low light / blur / combined','384 test pairs per setting'),('Public LOL examples','3 official low-light images','Visual check'),('Public GoPro examples','2 official blur / sharp pairs','Estimated-kernel test'),('Physical-camera subset','0 captures','Not completed')]
    for j,r in enumerate(data):
        for x,w,t in zip(xcols,ws,r):
            s.rect(x,144+j*43,w,43,'FFFFFF' if j%2==0 else 'F0EEE8');s.text(x+12,156+j*43,w-24,t,size=13,color=ORANGE if j==4 else NAVY)
    s.text(42,389,876,'Each original has mild, medium, and severe versions.',size=21,bold=True)
    s.text(42,429,876,'All versions of one original stay in the same split.',size=18,color=MUTED)
    s.text(42,465,876,'Parameters were chosen using the 32 validation images.',size=16,color=MUTED)
    footer(s,3,'LOL: Wei et al., 2018 / GoPro: Nah et al., 2017')
    s=d.slide('Low-light results','04 / Zanyi Wang')
    slide_table(s,42,110,510,'low_light',['Input','MSRCR','Gamma','DenoisedGamma','ConfidenceOnly','OCRSelect'])
    s.text(582,115,336,'Methods',size=22,bold=True)
    s.text(582,155,336,'MSRCR: local contrast and color\nGamma: brighten dark pixels\nDenoised gamma: smooth first',size=17,lh=1.6)
    s.text(582,260,336,'Gamma exponent: 0.7\nDenoising sigma: 0.65 pixels',size=16,color=MUTED,lh=1.5)
    s.image(FIG/'low_light.png',42,344,876,115,fill='F7F4ED')
    s.text(42,475,876,'Denoising improves PSNR, but gives slightly more reading errors than gamma alone.',size=15,color=NAVY)
    footer(s,4,'384 test pairs / MSRCR: Petro et al., 2014')
    s=d.slide('Motion-blur results','05 / Max Huang')
    slide_table(s,42,110,510,'motion_blur',['Input','Wiener','RL','ConfidenceOnly','OCRSelect'])
    s.text(582,115,336,'Methods',size=22,bold=True)
    s.text(582,155,336,'Wiener: K = 0.003\nRichardson-Lucy: 32 iterations',size=18,lh=1.6)
    s.text(582,230,336,'Both use the correct blur kernel\nin the generated test images.',size=16,color=MUTED,lh=1.4)
    s.text(42,302,876,'GoPro example: kernel estimated from the blurred image',size=16,color=MUTED)
    s.image(FIG/'public_blur.png',42,327,876,126,fill='F7F4ED')
    s.text(42,470,876,'The estimated kernel creates ringing on this image; the original looks better.',size=16,color=NAVY)
    footer(s,5,'GoPro example: Nah et al., 2017')
    s=d.slide('Low light and motion blur together','06 / Combined results')
    ms=['Input','EnhanceThenWiener','WienerThenEnhance','EnhanceThenRL','RLThenEnhance','ConfidenceOnly','OCRSelect']
    slide_table(s,42,110,565,'combined',ms)
    b=best('combined')
    s.text(633,115,285,'Does the order matter?',size=22,bold=True)
    s.text(633,161,285,'E = denoised gamma\nRL = Richardson-Lucy',size=17,color=MUTED,lh=1.5)
    s.text(633,232,285,'Best fixed order: E then RL\nCER: '+pct(g('combined','EnhanceThenRL')['cer'])+'%',size=18,lh=1.4)
    s.text(633,305,285,'Mean-confidence selection:\n'+pct(b['cer'])+'% CER',size=18,color=TEAL,lh=1.4)
    s.image(FIG/'combined.png',42,377,876,117,fill='F7F4ED')
    footer(s,6)
    s=d.slide('Results by severity','07 / Discussion')
    s.image(FIG/'severity.png',42,104,876,245,fill='F7F4ED')
    s.text(42,368,425,'Combined CER: two selection rules',size=20,bold=True)
    s.text(42,409,425,'Mean confidence: '+pct(g('combined','ConfidenceOnly')['cer'])+'%\nCoverage: '+pct(g('combined','OCRSelect')['cer'])+'%',size=17,lh=1.5)
    s.text(507,368,411,'What we have not tested',size=20,bold=True)
    s.text(507,409,411,'Camera captures, more layout types,\nand a second OCR engine.',size=17,lh=1.5,color=MUTED)
    footer(s,7,'Uncertainty: bootstrap over source images')
    s=d.slide('Conclusion','08 / Final results')
    s.text(42,113,876,'Input CER and the lowest average CER among the methods tested',size=21,bold=True)
    for x,art,label in [(42,'low_light','Low light'),(344,'motion_blur','Motion blur'),(646,'combined','Both')]:
        s.text(x,170,270,label,size=18,color=MUTED)
        s.text(x,204,270,pct(g(art,'Input')['cer'])+'% to '+pct(best(art)['cer'])+'%',size=31,bold=True,color=TEAL)
        s.text(x,249,270,SHORT[best(art)['method']],size=15,color=MUTED)
    s.line(42,287,876)
    s.text(42,312,876,'The preferred selection score depends on the artifact.',size=21)
    s.text(42,357,876,'For both artifacts, enhancement followed by RL was the best fixed order.',size=20)
    s.text(42,412,876,'Next: camera images and better blur-kernel estimation.',size=20,color=MUTED)
    s.text(42,465,876,'Zanyi: low light  |  Max: motion blur  |  Shared: combined tests and report',size=15,color=MUTED)
    footer(s,8)
    for sl,note in zip(d.slides,sp):sl.notes(f"{note['speaker']} | Target: {note['seconds']} seconds\n\n{note['text']}")
    pptpath=OUT/'Final_Presentation.pptx';d.ppt.save(pptpath)
    embed_fonts(pptpath,[('Barlow','regular',FONT_REG),('Barlow','bold',FONT_BOLD),('Barlow Condensed','bold',FONT_TITLE),('IBM Plex Mono Medium','regular',FONT_LABEL)])
    d.pdf.set_metadata(dict(title=TITLE,author='Zanyi Wang; Max Huang'))
    d.pdf.save(OUT/'Final_Presentation.pdf',garbage=4,deflate=True)
    (ROOT/'layout_audit.json').write_text(json.dumps(d.audit,indent=2))
    (ROOT/'speaker_script.json').write_text(json.dumps(sp,indent=2))
    return sp

def build_notes(sp):
    story=[P('Final presentation: speaker notes','TitleFinal'),P('8 slides · 8:00 target · both members participate','SmallFinal')]
    story.append(P('Zanyi Wang: slides 1–4 (3:35). Max Huang: slides 5–8 (4:25). Timings are rehearsal targets, not measured speaking durations. Stay within 7:45–8:15.','BodyFinal'))
    for i,r in enumerate(sp,1):
        story.append(KeepTogether([P(f'{i:02d}. {r["title"]}','H2Final'),P(f'{r["speaker"]} · {r["seconds"]} seconds','SmallFinal'),P(escape(r['text']),'BodyFinal')]))
    story.append(PageBreak());story.append(P('Questions to prepare for','H1Final'))
    qa=[
       ('Did you collect camera images?','No. We generated 160 original images so we could compare with clean references and exact text. We did not finish the planned camera collection.'),
       ('Why does the final title differ from the proposal?','We narrowed the project to classical methods and OCR-based selection that we could test on CPU. The editing model and CGR from the proposal remain unfinished.'),
       ('Does selection use the correct answer?','No. Selection uses only the candidate OCR words and their confidence. Ground-truth text is used for validation parameter selection and final evaluation, never for per-test-image selection.'),
       ('Does the selector always help?','No. Either rule can choose incorrectly on an individual image. Mean confidence may prefer an incomplete reading; coverage may reward extra, incorrect characters. The preferred rule depends on the artifact and the metric.'),
       ('Why not use only PSNR?','The downstream goal is accurate transcription. PSNR measures pixel error, which need not rank methods in the same order as character error rate.'),
       ('Are you reporting a full LOL or GoPro benchmark?','No. We used three LOL images for visual comparison and two GoPro pairs to check estimated kernels. Those samples are too small for a benchmark claim.'),
       ('What is counted by CER?','Levenshtein edit distance after uppercasing and removing everything except A–Z and 0–9, divided by ground-truth length. Punctuation and layout are excluded; the main numbers are per-image macro averages.'),
       ('Why can the joint order matter?','Gamma enhancement is nonlinear and changes both signal and noise. Applying a deconvolution before or after it produces different outputs; the experiment measures those alternatives.'),
       ('How were the intervals computed?','We resample the 128 source images, keeping all three severity variants from each source together, for 4,000 paired bootstrap resamples.'),
       ('What must we submit?','Every member submits the final presentation file by the course deadline. The report is a separate submission due December 11 at 11:59 pm. The handout does not specify the final report page count or accepted file extensions; follow the Canvas assignment settings.'),
    ]
    for q,a in qa:story.extend([P(q,'H2Final'),P(escape(a),'BodyFinal')])
    doc=SimpleDocTemplate(str(OUT/'Speaker_Notes.pdf'),pagesize=(612,792),leftMargin=50,rightMargin=50,topMargin=45,bottomMargin=58,title='ECE 253 final speaker notes',author='Wang & Huang')
    doc.build(story,onFirstPage=page_footer,onLaterPages=page_footer)

if __name__=='__main__':
    sp=build_deck();build_notes(sp)
    print('Built final deliverables in',OUT)
    print('Script seconds:',sum(s['seconds'] for s in sp),'words:',sum(len(re.findall(r"\b[\w'-]+\b",s['text'])) for s in sp))
