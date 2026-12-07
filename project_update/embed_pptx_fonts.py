"""Embed the deck's OFL fonts as uncompressed EOT font parts.

EOT 2.1 structure: https://www.w3.org/submissions/EOT/#Version2
PowerPoint font part type: application/x-fontdata.
"""
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
import struct
import zipfile

from fontTools.ttLib import TTFont
from lxml import etree as ET

P='http://schemas.openxmlformats.org/presentationml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'


def eot(font_path):
    data=Path(font_path).read_bytes();font=TTFont(BytesIO(data));os2=font['OS/2']
    if os2.fsType & (0x2|0x200):raise ValueError('Embedding not allowed')
    fields=['bFamilyType','bSerifStyle','bWeight','bProportion','bContrast',
            'bStrokeVariation','bArmStyle','bLetterForm','bMidline','bXHeight']
    panose=bytes(getattr(os2.panose,k) for k in fields)
    names=bytearray()
    for name_id in [1,2,5,4]:
        name=(font['name'].getDebugName(name_id) or '').encode('utf-16-le')
        names+=struct.pack('<HH',0,len(name))+name
    names+=struct.pack('<HH',0,0)  # Padding5, empty RootString.
    size=80+len(names)+len(data)
    header=struct.pack('<4I10sBBIHH7I4I',size,len(data),0x00020001,0,
        panose,1,int(bool(os2.fsSelection&1)),os2.usWeightClass,os2.fsType,0x504C,
        *[getattr(os2,f'ulUnicodeRange{i}') for i in range(1,5)],
        getattr(os2,'ulCodePageRange1',0),getattr(os2,'ulCodePageRange2',0),
        font['head'].checkSumAdjustment,0,0,0,0)
    result=header+bytes(names)+data
    assert len(header)==80 and len(result)==size and result[-len(data):]==data
    return result


def embed_fonts(pptx_path, fonts):
    pptx_path=Path(pptx_path)
    with zipfile.ZipFile(pptx_path) as z:parts={n:z.read(n) for n in z.namelist()}
    root=ET.fromstring(parts['ppt/presentation.xml'])
    rels=ET.fromstring(parts['ppt/_rels/presentation.xml.rels'])
    types=ET.fromstring(parts['[Content_Types].xml'])
    root.set('embedTrueTypeFonts','1');root.set('saveSubsetFonts','0')
    lst=ET.Element(f'{{{P}}}embeddedFontLst')
    following=['custShowLst','photoAlbum','custDataLst','kinsoku','defaultTextStyle','modifyVerifier','extLst']
    before=next((i for i,c in enumerate(root) if ET.QName(c).localname in following),len(root))
    root.insert(before,lst)
    used={r.get('Id') for r in rels}
    counter=1;groups=OrderedDict()
    for i,(family,style,path) in enumerate(fonts,1):
        while f'rId{counter}' in used:counter+=1
        rid=f'rId{counter}';used.add(rid)
        rel=ET.SubElement(rels,f'{{{REL}}}Relationship')
        rel.set('Id',rid);rel.set('Type',R+'/font');rel.set('Target',f'fonts/font{i}.fntdata')
        parts[f'ppt/fonts/font{i}.fntdata']=eot(path)
        if family not in groups:
            entry=ET.SubElement(lst,f'{{{P}}}embeddedFont')
            face=ET.SubElement(entry,f'{{{P}}}font');face.set('typeface',family)
            groups[family]=entry
        record=ET.SubElement(groups[family],f'{{{P}}}{style}');record.set(f'{{{R}}}id',rid)
    if not any(c.get('Extension')=='fntdata' for c in types):
        entry=ET.SubElement(types,f'{{{CT}}}Default')
        entry.set('Extension','fntdata');entry.set('ContentType','application/x-fontdata')
    for name,node in [('ppt/presentation.xml',root),('ppt/_rels/presentation.xml.rels',rels),('[Content_Types].xml',types)]:
        parts[name]=ET.tostring(node,xml_declaration=True,encoding='UTF-8',standalone=True)
    with zipfile.ZipFile(pptx_path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in parts.items():z.writestr(name,data)
