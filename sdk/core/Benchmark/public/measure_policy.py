"""Offline count of Python source. Deliberately never import the submission.
Use on a fresh read-only copy of the policy, not site-packages or the SDK.
"""
import ast,hashlib,io,json,tokenize,sys
from pathlib import Path
import argparse

SKIP={tokenize.COMMENT,tokenize.ENCODING,tokenize.INDENT,tokenize.DEDENT,
      tokenize.ENDMARKER,tokenize.NL,tokenize.NEWLINE}
def measure(source):
    tree=ast.parse(source,filename='<source>',mode='exec')
    decisions=0;stmts=0;docs=set()
    for n in ast.walk(tree):
        if isinstance(n,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            if ast.get_docstring(n,clean=False)is not None:
                doc=n.body[0];docs.add((doc.lineno,doc.col_offset))
        if isinstance(n,ast.stmt):stmts+=1
        if isinstance(n,(ast.If,ast.IfExp,ast.For,ast.AsyncFor,ast.While,ast.ExceptHandler)):
            decisions+=1
        elif isinstance(n,ast.BoolOp):decisions+=len(n.values)-1
        elif isinstance(n,ast.Compare):decisions+=len(n.ops)-1
        elif isinstance(n,ast.comprehension):decisions+=1+len(n.ifs)
        elif isinstance(n,ast.match_case):decisions+=1+bool(n.guard)
    bits=[t for t in tokenize.generate_tokens(io.StringIO(source).readline)
          if t.type not in SKIP and not (t.type==tokenize.STRING and t.start in docs)]
    return dict(branches=decisions,statements=stmts-len(docs),tokens=len(bits))
def parameters(obj):
    if set(obj)!={'required','optional','explanation'} or not isinstance(obj['explanation'],str)or not obj['explanation'].strip():
        raise ValueError('supply an explanation of all transfer inputs')
    names=set();total=0
    for label in ('required','optional'):
        if not isinstance(obj[label],list):raise ValueError(label)
        for r in obj[label]:
            if set(r)!={'name','units','scalars','origin'}:raise ValueError('parameter fields')
            if type(r['scalars'])is not int or not 1<=r['scalars']<=1_000_000:raise ValueError('scalar count')
            if any(type(r[k])is not str or not r[k].strip() for k in ('name','origin','units')):raise ValueError('input declaration')
            name=r['name'].strip()
            if name in names:raise ValueError('duplicate input')
            names.add(name)
            if label=='required':total+=r['scalars']
    return total

def measure_tree(root,transfer):
    root=Path(root)
    if not root.is_dir()or root.is_symlink()or getattr(root,'is_junction',lambda:False)():raise ValueError('submission directory')
    source={};manifest={};artifacts=0
    for p in sorted(root.rglob('*')):
        if p.is_symlink()or getattr(p,'is_junction',lambda:False)() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError('submit actual files, without links')
        if p.is_dir():continue
        if not p.is_file():raise ValueError('expected regular file')
        key=p.relative_to(root).as_posix()
        if p.suffix.lower() not in ('.py','.json','.onnx','.png','.md','.txt','.csv'):
            raise ValueError('undeclared file '+key)
        if p.name.lower()=='auv27.py':raise ValueError('install the identical SDK outside the policy folder')
        if p.stat().st_size>128*1024**2:raise ValueError('review large auxiliary assets separately')
        data=p.read_bytes()
        manifest[key]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        if p.suffix.lower()=='.py':
            source[key]=measure(data.decode('utf-8-sig').replace('\r\n','\n'))
        elif p.suffix.lower()=='.onnx':artifacts+=len(data)
    if not source:raise ValueError('no source submitted')
    total={k:sum(q[k] for q in source.values()) for k in ('tokens','statements','branches')}
    signature=hashlib.sha256(json.dumps([manifest,transfer],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(**total,manual=parameters(transfer),model_bytes=artifacts,files=manifest,by_source=source,
                python=sys.version.split()[0],submission=signature,transfer=transfer)

def main():
    a=argparse.ArgumentParser(description='只统计代码，不加载参赛模块')
    a.add_argument('policy',type=Path);a.add_argument('transfer',type=Path)
    a.add_argument('--output',type=Path,help='赛前登记，写入新的 UTF-8 文件')
    args=a.parse_args()
    info=measure_tree(args.policy,json.loads(args.transfer.read_bytes()))
    if args.output:
        with args.output.open('x',encoding='utf8')as f:json.dump(info,f,ensure_ascii=False,indent=2)
        print(info['submission'])
    else:print(json.dumps(info,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
