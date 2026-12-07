"""Small shared layout engine for an editable PPTX and matching vector PDF."""
from io import BytesIO
from pathlib import Path

import fitz
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Pt

WIDTH, HEIGHT = 960, 540
FONT_DIR = Path(__file__).resolve().parent/'fonts'
if not FONT_DIR.exists(): FONT_DIR = Path('/usr/share/fonts/truetype/dejavu')
FONT_REG = FONT_DIR/'Barlow-Regular.ttf'
FONT_BOLD = FONT_DIR/'Barlow-Bold.ttf'
FONT_TITLE = FONT_DIR/'BarlowCondensed-Bold.ttf'
FONT_LABEL = FONT_DIR/'IBMPlexMono-Medium.ttf'
PDF_FONTS = {False:fitz.Font(fontfile=str(FONT_REG)),True:fitz.Font(fontfile=str(FONT_BOLD)),
             'title':fitz.Font(fontfile=str(FONT_TITLE)),'label':fitz.Font(fontfile=str(FONT_LABEL))}
BG = 'F7F4ED'
NAVY = '152033'
TEAL = '3158E8'
ORANGE = 'BE582F'
MUTED = '606775'
LINE = 'D7D5D0'
WHITE = 'FFFFFF'


def rgb(h):return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))
def ppt_color(h):return RGBColor.from_string(h)


def wrap(text, width, size, bold=False, role=None):
    out=[]
    for para in text.split('\n'):
        words=para.split();line=''
        if not words:out.append('');continue
        for word in words:
            candidate=(line+' '+word).strip()
            if PDF_FONTS[role or bold].text_length(candidate,fontsize=size)>width and line:
                out.append(line);line=word
            else:line=candidate
        out.append(line)
    return out


class Deck:
    def __init__(self):
        self.ppt=Presentation();self.ppt.slide_width=Pt(WIDTH);self.ppt.slide_height=Pt(HEIGHT)
        self.ppt.core_properties.title='Fidelity-Aware Image Restoration | ECE 253 Project Update'
        self.ppt.core_properties.author='Zanyi Wang; Max Huang'
        self.ppt.core_properties.subject='Low-light and motion-blur restoration: preliminary classical results'
        self.pdf=fitz.open();self.slides=[];self.audit=[]

    def slide(self, title=None, kicker=None, dark=False):
        s=Slide(self,dark);self.slides.append(s)
        if title:
            s.rect(24,31,4,59,TEAL)
            s.text(42,29,875,kicker.upper(),size=9,color=MUTED,role='label')
            s.text(42,49,875,title,size=38,bold=True,role='title')
        return s

    def save(self,folder):
        self.ppt.save(folder/'ECE253_Project_Update_EN.pptx')
        from embed_pptx_fonts import embed_fonts
        embed_fonts(folder/'ECE253_Project_Update_EN.pptx',[
            ('Barlow','regular',FONT_REG),('Barlow','bold',FONT_BOLD),
            ('Barlow Condensed','bold',FONT_TITLE),('IBM Plex Mono Medium','regular',FONT_LABEL)])
        self.pdf.set_metadata(dict(title='ECE 253 Project Update',author='Zanyi Wang; Max Huang'))
        self.pdf.save(folder/'ECE253_Project_Update_EN.pdf',garbage=4,deflate=True)
        previews=folder/'previews';previews.mkdir(exist_ok=True)
        for i,p in enumerate(self.pdf):p.get_pixmap(matrix=fitz.Matrix(1.4,1.4)).save(previews/f'slide_{i+1:02d}.png')


class Slide:
    def __init__(self,deck,dark=False):
        self.deck=deck;self.dark=dark
        self.ppt=deck.ppt.slides.add_slide(deck.ppt.slide_layouts[6])
        self.pdf=deck.pdf.new_page(width=WIDTH,height=HEIGHT)
        self.pdf.insert_font(fontname='DV',fontfile=str(FONT_REG))
        self.pdf.insert_font(fontname='DVB',fontfile=str(FONT_BOLD))
        self.pdf.insert_font(fontname='TITLE',fontfile=str(FONT_TITLE))
        self.pdf.insert_font(fontname='LABEL',fontfile=str(FONT_LABEL))
        self.ppt.background.fill.solid();self.ppt.background.fill.fore_color.rgb=ppt_color(NAVY if dark else BG)
        self.pdf.draw_rect(self.pdf.rect,fill=rgb(NAVY if dark else BG),color=None)

    def rect(self,x,y,w,h,fill=WHITE,line=None,lw=1):
        fill={'E1EEEB':'E7ECFF','E7EDE8':'EDEBE5','E9ECE8':'EDEBE5',
              'EDF0EC':'F0EEE8','214656':'202C43'}.get(fill,fill)
        sh=self.ppt.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(x),Pt(y),Pt(w),Pt(h))
        sh.fill.solid();sh.fill.fore_color.rgb=ppt_color(fill)
        if line:sh.line.color.rgb=ppt_color(line);sh.line.width=Pt(lw)
        else:sh.line.fill.background()
        self.pdf.draw_rect(fitz.Rect(x,y,x+w,y+h),fill=rgb(fill),color=rgb(line) if line else None,width=lw)
        return sh

    def text(self,x,y,w,text,size=18,color=None,bold=False,lh=1.22,role=None):
        color=color or (WHITE if self.dark else NAVY)
        lines=wrap(str(text),w-2,size,bold,role)
        family={'title':'Barlow Condensed','label':'IBM Plex Mono Medium'}.get(role,'Barlow')
        pdf_font={'title':'TITLE','label':'LABEL'}.get(role,'DVB' if bold else 'DV')
        height=len(lines)*size*lh+4
        box=self.ppt.shapes.add_textbox(Pt(x),Pt(y),Pt(w),Pt(height+2))
        tf=box.text_frame;tf.clear();tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.word_wrap=False;tf.vertical_anchor=MSO_ANCHOR.TOP
        for i,line in enumerate(lines):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            p.space_before=Pt(0);p.space_after=Pt(0);p.line_spacing=Pt(size*lh)
            run=p.add_run();run.text=line;run.font.name=family;run.font.size=Pt(size);run.font.bold=bold if role!='label' else False;run.font.color.rgb=ppt_color(color)
            self.pdf.insert_text((x,y+size*.96+i*size*lh),line,fontname=pdf_font,fontsize=size,color=rgb(color))
        self.deck.audit.append(dict(slide=len(self.deck.slides),x=x,y=y,w=w,h=height,text=str(text)))
        if x<0 or y<0 or x+w>WIDTH+1 or y+height>HEIGHT+1:
            raise ValueError(f'Text exceeds slide: {text}')
        return y+height

    def line(self,x,y,w,color=LINE):self.rect(x,y,w,.7,color)

    def arrow(self,x,y,w=15,h=8,color=MUTED):
        sh=self.ppt.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,Pt(x),Pt(y),Pt(w),Pt(h))
        sh.fill.solid();sh.fill.fore_color.rgb=ppt_color(color);sh.line.fill.background()
        points=[(x,y+h*.3),(x+w*.58,y+h*.3),(x+w*.58,y),(x+w,y+h*.5),
                (x+w*.58,y+h),(x+w*.58,y+h*.7),(x,y+h*.7)]
        self.pdf.draw_polyline(points,fill=rgb(color),color=None,closePath=True)

    def image(self,path,x,y,w,h,fill='E8EDEB',crop=None):
        self.rect(x,y,w,h,fill)
        im=Image.open(path).convert('RGB')
        if crop:im=im.crop(crop)
        scale=min(w/im.width,h/im.height);iw,ih=im.width*scale,im.height*scale
        ix,iy=x+(w-iw)/2,y+(h-ih)/2
        buf=BytesIO();im.save(buf,format='PNG');data=buf.getvalue()
        self.ppt.shapes.add_picture(BytesIO(data),Pt(ix),Pt(iy),Pt(iw),Pt(ih))
        self.pdf.insert_image(fitz.Rect(ix,iy,ix+iw,iy+ih),stream=data)

    def label(self,x,y,text,color=TEAL,w=250):self.text(x,y,w,text,size=9,role='label',color=color)

    def footer(self,number,source=''):
        color='A2AEC1' if self.dark else MUTED
        self.line(42,507,876,'344158' if self.dark else LINE)
        self.text(42,517,360,'ECE 253 / PROJECT UPDATE',size=8,role='label',color=color)
        if source:self.text(430,518,425,source,size=9,color=color)
        self.text(889,513,30,f'{number:02d}',size=13,role='label',color='A3B5FF' if self.dark else TEAL)

    def notes(self,text):self.ppt.notes_slide.notes_text_frame.text=text
