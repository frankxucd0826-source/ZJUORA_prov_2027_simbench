"""Run ONLY a trusted personal policy against the public practice set."""
from pathlib import Path
import argparse,datetime,os,sys,tempfile,shutil,json
ROOT=Path(__file__).resolve().parent
CORE=ROOT/'core/Benchmark'
sys.path.insert(0,str(CORE/'judge'))
sys.path.insert(0,str(CORE/'public'))
def personal(opts,row,plan,profile,exam,meters,out):
    """This code ships only in the public starter. Nothing is sent to a grading node."""
    from unittest.mock import patch
    import zipfile,series,ledger,meter
    import sim.round27 as arena
    from mission.courses import Course,digest,required
    source={}
    for path in opts.lessons:
        files=sorted(path.glob('*.json')) if path.is_dir() else [path]
        for f in files:
            if f.suffix.lower()=='.zip':
                with zipfile.ZipFile(f)as z:
                    obj=json.loads(z.read('course.json' if 'course.json'in z.namelist() else 'plan.json'))
            else:obj=json.loads(f.read_bytes())
            for data in obj['courses'].values() if 'courses'in obj else [obj]:
                leg=Course.parse(data)
                if leg.key in source:raise ValueError('同一航段只选一份 · '+leg.key)
                source[leg.key]=leg
    teams={leg.tape.team for leg in source.values()}
    if len(teams)!=1:raise ValueError('请选择同一艇型的一份或多份航段')
    team=teams.pop()
    spec=dict(row,id='personal',case=dict(row['case'],team=team))
    need=required(spec['case']['order'])
    automatic=[k for k in need if k not in source]
    print('个人练习 · 不参评',team,'手录或自选',list(source),'统一提供',automatic,flush=True)
    saved={};notes={}
    class Own(arena.Practice):
        def example_courses(self,d):
            if automatic:super().example_courses(d)
            for k in need:
                if k in source:r=self.shelf.add(source[k])
                else:r=self.shelf.index[self.shelf.choose(k,None)[0]]
                saved[k]=r['id'];notes[k]=r['notes']
            return dict(complete=True,lessons=list(saved))
        def action(self,d):
            if d['action']=='prepare-match':d=dict(d,courses=saved)
            return super().action(d)
    with patch.object(arena,'Practice',Own):
        session,m=series.run_local(spec,exam,1,plan,meters,opts.policy,profile)
    if profile!=meter.inspect(opts.policy,opts.transfer):raise ValueError('练习过程中策略文件发生改变')
    s,r=ledger.read_race(exam/'01',spec,plan)
    selection=ledger.read(exam/'01/prepared.json')['selected']
    ledger.expect(selection==saved,'航段交接不一致')
    q=ledger.combine(spec,s,r,m,profile,1)
    grade=ledger.score([q],profile,expected={'personal':spec['stratum']})['rows'][0]
    # No schedule id, grading receipt, seed, environment state or truth trace.
    brief={k:r.get(k) for k in ('seconds','lifted_A','lifted_C','arc_deg','orbit',
                 'strict_orbit','exposed','taxed','surfacings','trips','trips_back')} if r else {}
    ledger.put(out/'personal.json',dict(event='personal-only',ranked=False,team=team,order=spec['case']['order'],
        supplied={k:digest(v.data())for k,v in source.items()},automatic=automatic,notes=notes,
        delivery=session['lesson'],result=grade,performance=brief,resources=q['resources']))
    for k,v in notes.items():
        if v:print(k,' / '.join(v))
    print('个人练习',grade['status'],'任务分',grade['gross'],'扣分',grade['deduction'],'净分',grade['net'])
    print('仅供本机练习，不参加排名。详见',out/'personal.json',flush=True)

def lane(work,out,index,stride):
    """An independent simulator per lane. Retain the policy log and compact
    score inputs only. No parallel observer ever patches another one's classes."""
    import series,ledger,meter
    work=Path(work);out=Path(out)
    req=ledger.read(work/'run.json')
    policy=Path(req['policy']);form=Path(req['form']);profile=req['profile']
    for i,row in enumerate(req['rows'],1):
        if (i-1)%stride!=index:continue
        print(str(i)+'/'+str(len(req['rows'])),row['id'],'正在录制示教和运行闭环',flush=True)
        with tempfile.TemporaryDirectory(dir=work,prefix=f'event-{i:02d}-') as tmp:
            exam=Path(tmp)/'observer';meters=Path(tmp)/'meters'
            exam.mkdir();meters.mkdir()
            try:
                session,m=series.run_local(row,exam,i,req['plan'],meters,policy,profile)
                if profile!=meter.inspect(policy,form):raise ValueError('练习过程中策略文件发生改变')
                evidence=ledger.collect(row,req['plan'],profile,exam,meters,i,demo=req['demo'])
                ledger.put(work/f'item-{i:02d}.json',evidence)
                print(row['id'],session['status'],flush=True)
            finally:
                log=meters/f'{i:02d}'/'client.log'
                if log.exists():shutil.copyfile(log,out/f'client_{i:02d}.log')

def practice(rows,table,plan,profile,opts,work,out):
    import series,ledger,subprocess
    demo=len(rows)!=len(table['entries'])
    ledger.put(work/'run.json',dict(rows=rows,profile=profile,plan=plan,demo=demo,
           policy=str(opts.policy),form=str(opts.transfer.resolve())))
    n=min(opts.jobs,len(rows))
    if n==1:lane(work,out,0,1)
    else:
        from concurrent.futures import ThreadPoolExecutor
        def launch(j):
            script=("import runpy,sys; runpy.run_path(sys.argv[1])['lane']("
                    "sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5]))")
            subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',script,str(ROOT/'practice.py'),
                str(work),str(out),str(j),str(n)],stdin=subprocess.DEVNULL,check=True,creationflags=0x08000000)
        with ThreadPoolExecutor(max_workers=n)as pool:list(pool.map(launch,range(n)))
    evidence=[ledger.read(work/f'item-{i:02d}.json') for i in range(1,len(rows)+1)]
    from public_lots import lessons
    if lessons:ledger.verify_lessons(lessons,plan['digest'],[r[2] for r in evidence])
    return ledger.conclude(table,rows,plan,profile,evidence,work/'output',demo=demo)

def main():
    ap=argparse.ArgumentParser(description='本地练习，只运行自己的可信代码')
    ap.add_argument('--policy',type=Path,default=ROOT/'starter/policy',help='包含 entry.py 的算法目录，默认使用巡航示例')
    ap.add_argument('--transfer',type=Path,help='迁移声明，默认读取算法目录同级的 transfer.json')
    ap.add_argument('--output',type=Path)
    g=ap.add_mutually_exclusive_group()
    g.add_argument('--case',metavar='P01..P256')
    g.add_argument('--block',type=int,choices=range(1,17),help='一组 16 场，不排总榜')
    ap.add_argument('--jobs',type=int,choices=range(1,7),default=1,help='本地并行场数，默认为 1。并行会影响计时和资源分')
    g.add_argument('--all',action='store_true')
    ap.add_argument('--lessons',type=Path,nargs='+',help='个人练习，航段 JSON、目录或比赛台导出 ZIP')
    opts=ap.parse_args()
    opts.policy=opts.policy.resolve()
    if opts.transfer is None:opts.transfer=opts.policy.parent/'transfer.json'
    print('策略目录',opts.policy,'迁移声明',opts.transfer.resolve(),flush=True)
    if opts.lessons and (opts.all or opts.block):ap.error('个人练习请选择一场公开水况')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','OPENBLAS_NUM_THREADS','OPENCV_FOR_THREADS_NUM'):os.environ[k]='1'
    os.environ['OPENCV_OPENCL_RUNTIME']='disabled'
    import series,ledger,meter
    from public_lots import practice_table,notice
    table=practice_table()
    ledger.validate(table)
    if table['split']!='public' or ledger.seal(table)!=notice['sha256']:raise ValueError('练习环境版本不匹配')
    if opts.case is not None and opts.case not in {q['id'] for q in table['entries']}:ap.error('请指定 P01 至 P256')
    case=None if opts.all or opts.block else (opts.case or 'P01')
    label=f'block{opts.block:02d}'if opts.block else case or 'all'
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    out=(opts.output or ROOT/'results'/(stamp+'_'+label+('_own'if opts.lessons else ''))).resolve()
    if out.is_relative_to(opts.policy.resolve()):ap.error('请将结果放在算法目录之外')
    out.mkdir(exist_ok=False,parents=True)
    print('结果将保存到',out,flush=True)
    # Interactive API and score report only. Logs contain the contestant's
    # own output. The private fixture never appears on this host.
    with tempfile.TemporaryDirectory(prefix='A27-practice-')as tmp:
        work=Path(tmp)/'practice'
        try:
            rows,plan,profile,exam,meters=series.local_setup(table,work,opts.policy,opts.transfer,case,opts.block)
            print('本次登记',profile['submission'],'手填量',profile['manual'],flush=True)
            if opts.lessons:
                return personal(opts,rows[0],plan,profile,exam,meters,out)
            head=practice(rows,table,plan,profile,opts,work,out)
            for name in ('score.html','score.json'):shutil.copyfile(work/'output'/name,out/name)
            if opts.block:print('公开分组',opts.block,'水上均分',head['equal_stratum_net'],'不排总榜',flush=True)
            else:series.render(head)
        finally:
            profile=work/'meters/profile.json'
            if profile.is_file():shutil.copyfile(profile,out/'profile.json')
            for f in (work/'meters').glob('*/client.log'):shutil.copyfile(f,out/('client_'+f.parent.name+'.log'))
    print('打开成绩单',out/'score.html',flush=True)
if __name__=='__main__':main()
