from pathlib import Path
import io, shutil, subprocess, sys, tempfile, json
import fitz
from PIL import Image
import augment_world_memory_series as m

M=Path(__file__).parent
base=Path(tempfile.mkdtemp(prefix='wmfigtest-'))
repo=base/'site'
for slug in ['WM_01_why_memory','WM_02_vmem','WM_17_summary','WM_23_memoryvla']:
    d=repo/'content'/'post'/'world_memory'/slug
    d.mkdir(parents=True)
    d.joinpath('index.md').write_text('---\ntitle: "unit-test"\n---\n\n# Title\n\n## 1. 问题\n\n这一篇是什么。\n\n## 2. 背景\n\n内容。\n\n## 3. 方法总览\n\n长段原文必须保留，包含信息。\n\n## 4. 核心原理\n\n关于核心技术的描述。\n\n## 6. 实验与消融\n\n原始结果内容。\n\n',encoding='utf8')
pdf_dir=base/'pdf'
pdf_dir.mkdir()
for spec in [x for x in json.loads((M/'world_memory_figures.json').read_text(encoding='utf8'))['papers'] if x['slug'] in ('WM_02_vmem','WM_23_memoryvla')]:
    d=fitz.open()
    captions=[
      'Figure 1: Overview framework of the proposed system architecture and model pipeline.',
      'Figure 2: Memory module retrieval, object perceptual and cognitive memory bank with key features.',
      'Figure 3: Qualitative comparison and experimental results for long-horizon memory benchmark.',
    ]
    for n,caption in enumerate(captions):
        p=d.new_page(width=612,height=792)
        p.draw_rect(fitz.Rect(32,115,570,490),fill=(.91,.94,.98))
        p.insert_text((50,180),f'Figure {n+1} source diagram',fontsize=24)
        p.insert_textbox(fitz.Rect(38,501,568,570),caption,fontsize=12,fontname='helv')
    d.save(pdf_dir/(spec['arxiv']+'.pdf'))
cmd=[sys.executable,str(M/'augment_world_memory_series.py'),'--repo',str(repo),'--pdf-dir',str(pdf_dir),'--offline','--only','WM_01_why_memory,WM_02_vmem,WM_17_summary,WM_23_memoryvla']

def run(mode):
    x=subprocess.run(cmd+[mode],capture_output=True,text=True,timeout=35)
    print('RUN',mode,'return',x.returncode,'\n'+x.stdout[-1300:],'\nSTDERR '+x.stderr[-200:])
    assert x.returncode==0,(x.stderr,x.stdout)

run('--check')
run('--write')
for slug,expected in [('WM_01_why_memory',2),('WM_02_vmem',3),('WM_17_summary',2),('WM_23_memoryvla',3)]:
    d=repo/'content'/'post'/'world_memory'/slug
    s=(d/'index.md').read_text(encoding='utf8')
    print('CHECK images:',slug,s.count('WMFIGS:BEGIN'))
    assert '长段原文必须保留' in s
    assert s.count('WMFIGS:BEGIN')==expected,(slug,s.count('WMFIGS:BEGIN'))
    assert len(list((d/'images').glob('wmfig_*')))==expected
run('--write')
run('--undo')
for slug in ['WM_01_why_memory','WM_02_vmem','WM_17_summary','WM_23_memoryvla']:
    p=repo/'content'/'post'/'world_memory'/slug/'index.md'
    assert 'WMFIGS' not in p.read_text(encoding='utf8')
shutil.rmtree(base)
print('PASS!')
