"""Verify the two public distributions or export a clean meter station.
Run with the supplied interpreter and a new output directory.
"""
import argparse,hashlib,json,shutil,sys,os
from pathlib import Path
R=Path(__file__).resolve().parent
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(root,*names):
    files={};editions=set()
    for name in names:
        item=json.loads((root/(name+'.json')).read_bytes())
        editions.add(item['edition'])
        for key,d in item['files'].items():
            q=root/key
            if key in files or not q.resolve().is_relative_to(root)or not q.is_file()or digest(q)!=d:
                raise ValueError('文件校验未通过 '+key)
            files[key]=d
    if len(editions)!=1:raise ValueError('公开题和练习环境版本不符')
    return files,editions.pop()
def main():
    a=argparse.ArgumentParser(description='核对公开练习文件，或制作独立计量端。不会导入任何参赛算法。')
    a.add_argument('--client',type=Path,help='指定全新的目录，提取计量端')
    args=a.parse_args()
    if (R/'client.json').is_file():
        if args.client:a.error('计量端不再制作副本')
        files,edition=verify(R,'client')
        actual={p.relative_to(R).as_posix()for p in R.rglob('*')if p.is_file()}-{'client.json'}
        if actual!=set(files):raise ValueError('计量端目录内存在额外文件。提交和计量数据应放在其他目录。')
        print('独立计量文件核对通过',edition,len(files));return
    files,edition=verify(R,'public','engine')
    print('公开题和练习环境配套',edition,len(files))
    if not args.client:return
    out=args.client.resolve()
    if out.is_relative_to(R):a.error('请将监考计量端生成到练习目录之外')
    out.mkdir(parents=True,exist_ok=False)
    keep={k:v for k,v in files.items()if k.startswith(('runtime/','core/Benchmark/public/')) or
          k in ('Verify.cmd','verify.py','Measure.cmd','Meter.cmd','计量端说明.md')}
    for k in keep:
        d=out/k;d.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(R/k,d)
    with (out/'client.json').open('x',encoding='utf8')as f:
        json.dump(dict(edition=edition,files=keep),f,ensure_ascii=False,indent=2,sort_keys=True)
    verify(out,'client')
    print('生成独立计量端',out,len(keep),'清单 SHA256',digest(out/'client.json'))
if __name__=='__main__':main()
