"""Compile the report, and publish the local PDF only when required fields are filled."""
from pathlib import Path
import json,shutil,subprocess,sys
import fitz

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
settings=json.loads((HERE/'settings.json').read_text())
contrib=settings.get('contributions')
if not contrib or set(contrib)!={'Zanyi Wang','Max Huang'} or sum(contrib.values())!=100:
    raise SystemExit('Contribution percentages must be supplied by the team before the submission PDF is built.')
if not settings.get('github_url'):
    raise SystemExit('The published GitHub URL must be supplied before the submission PDF is built.')
subprocess.run([sys.executable,str(HERE/'make_report_data.py')],check=True)
tex=shutil.which('tectonic') or str(ROOT/'tools/tex/tectonic')
subprocess.run([tex,'report.tex','--keep-logs','--keep-intermediates'],cwd=HERE,check=True)
pdf=fitz.open(HERE/'report.pdf');text='\n'.join(p.get_text() for p in pdf)
assert len(pdf)>=8,len(pdf)
assert not any(s in text.lower() for s in ['awaiting','placeholder','undefined reference'])
assert settings['github_url'] in text.replace('\n','')
out=ROOT.parent/'Final_Submission';out.mkdir(exist_ok=True)
shutil.copy2(HERE/'report.pdf',out/'Final_Report.pdf')
print('Submission PDF:',out/'Final_Report.pdf',';',len(pdf),'pages')
