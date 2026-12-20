"""Windows x64 accounting for the policy process tree.

A meter is a counter, not a sandbox. Only run code you own here. Formal
submissions execute on a separate, disposable contestant machine.
"""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,ctypes as c,secrets
from ctypes import wintypes as w
from ctypes import byref as ref,sizeof
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure_policy import measure_tree

d=w.DWORD; h=w.HANDLE; p=c.c_void_p; w64=c.c_uint64; size=c.c_size_t
class Basic(c.Structure):
    _fields_=[('user',w64),('group',w64),('flags',d),('low',size),('high',size),('count',d),
              ('mask',size),('priority',d),('schedule',d)]
class Extended(c.Structure):
    _fields_=[('base',Basic),('io',w64*6),('pm',size),('gm',size),('peak_single',size),('peak_total',size)]
class Accounting(c.Structure):
    _fields_=[('user',w64),('kernel',w64),('u0',w64),('k0',w64),('faults',d),
              ('count',d),('live',d),('killed',d)]
def ok(v):
    if not v:raise c.WinError(c.get_last_error())
    return v
def configure():
    if sys.platform!='win32' or sizeof(Extended)!=144:raise OSError('Windows x64 meter required')
    api=c.WinDLL('kernel32',use_last_error=True)
    for name,restype,params in [
       ('CreateJobObjectW',h,(p,w.LPCWSTR)),('SetInformationJobObject',w.BOOL,(h,d,p,d)),
       ('QueryInformationJobObject',w.BOOL,(h,d,p,d,p)),('AssignProcessToJobObject',w.BOOL,(h,h)),
       ('IsProcessInJob',w.BOOL,(h,h,p)),('CloseHandle',w.BOOL,(h,)),('ResumeThread',d,(h,))]:
        call=getattr(api,name);call.argtypes=params;call.restype=restype
    return api

class Meter:
    """Create a suspended *new* client and bind it before resuming its thread.
    A named or pre-existing process is never modified. Counters include children.
    """
    def __init__(self):
        self.api=configure();self.job=ok(self.api.CreateJobObjectW(None,None))
        self.process=None
        try:
            e=Extended();e.base.flags=0x2000 # close own process group on exit
            ok(self.api.SetInformationJobObject(self.job,9,ref(e),sizeof(e)))
        except BaseException:
            self.close();raise
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    def close(self):
        if self.job:
            ok(self.api.CloseHandle(self.job));self.job=None
        if self.process:
            import _winapi as win
            win.CloseHandle(self.process);self.process=None
    def read(self,key,cls):
        data=cls()
        ok(self.api.QueryInformationJobObject(self.job,key,ref(data),sizeof(data),None))
        return data
    def launch(self,cmd,folder,*,check=None):
        import _winapi as win
        if self.process:raise RuntimeError('one process tree per meter')
        env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
                 NUMEXPR_NUM_THREADS='1',OPENCV_FOR_THREADS_NUM='1',OPENCV_OPENCL_RUNTIME='disabled')
        self.process,thread,self.pid,_=win.CreateProcess(str(cmd[0]),subprocess.list2cmdline(cmd),
            None,None,False,0x08000000|4,env,str(folder),subprocess.STARTUPINFO())
        try:
            ok(self.api.AssignProcessToJobObject(self.job,self.process))
            val=w.BOOL();ok(self.api.IsProcessInJob(self.process,self.job,ref(val)))
            if not val.value:raise RuntimeError('client outside measurement')
            if check:check(self.process)
            if self.api.ResumeThread(thread)!=1:raise OSError('client start')
        except BaseException:
            win.TerminateProcess(self.process,2)
            raise
        finally:win.CloseHandle(thread)
    def status(self):
        import _winapi as win
        if win.WaitForSingleObject(self.process,0)==win.WAIT_TIMEOUT:return None
        return win.GetExitCodeProcess(self.process)
    def finish(self,timeout=None):
        import _winapi as win
        wait=0xffffffff if timeout is None else max(0,int(timeout*1000))
        expired=win.WaitForSingleObject(self.process,wait)==win.WAIT_TIMEOUT
        end=time.monotonic()+2.
        while True:
            a=self.read(1,Accounting)
            if expired or not a.live or time.monotonic()>end:break
            time.sleep(.025)
        peak=self.read(9,Extended).peak_total
        if a.count<1 or peak<=0:raise RuntimeError('no client accounting')
        return dict(cpu_s=(a.user+a.kernel)*1.e-7,peak_MiB=peak/2**20,processes=int(a.count),
            exit=self.status(),expired=expired,remaining=int(a.live),method='win64-job-v1',python=sys.version.split()[0])
    def policy(self,policy,where,port,*,check=None,trial=''):
        args=[sys.executable,'-I','-B','-X','utf8','-c',
            'import runpy,sys;runpy.run_path(sys.argv.pop(1),run_name="__main__")',
            str(Path(__file__).with_name('participant.py').resolve()),str(Path(policy).resolve()),
            str(Path(where).resolve()/'client.log'),str(port),trial]
        self.launch(args,policy,check=check)
def write(path,data):
    with Path(path).open('x',encoding='utf8')as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def inspect(folder,form):
    data=measure_tree(folder,json.loads(Path(form).read_bytes()))
    if 'entry.py'not in data['files']:raise ValueError('missing entry.py')
    return data
def one(folder,where,profile,port,k,*,check=None,official=True):
    # An opaque random receipt ties a supervisor's meter to a judge trace.
    # It conveys no schedule order, problem key or seed, and is not a secret.
    sub=Path(where);sub.mkdir()
    trial=secrets.token_hex(16) if official else ''
    with Meter()as m:
        m.policy(folder,sub,port,check=check,trial=trial)
        result=m.finish(timeout=3600.)
    result.update(submission=profile['submission'],index=k,trial=trial)
    write(sub/'meter.json',result)
    return result
def batch(folder,form,output,port,count,*,check=None,official=True):
    profile=inspect(folder,form)
    if not 1<=count<=256:raise ValueError('count')
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)
    write(output/'profile.json',profile)
    for k in range(1,count+1):
        result=one(folder,output/f'{k:02d}',profile,port,k,check=check,official=official)
        if profile!=inspect(folder,form):raise ValueError('policy changed')
        print(f'{k}/{count}',result,flush=True)
    return profile
def main():
    parser=argparse.ArgumentParser(description='选手侧进程组计量。仅在独立评测机或本地用自有代码运行。')
    parser.add_argument('policy',type=Path);parser.add_argument('transfer',type=Path)
    parser.add_argument('output',type=Path);parser.add_argument('--port',type=int,default=27027)
    parser.add_argument('--count',type=int,default=1)
    parser.add_argument('--single-driver',action='store_true',help='与单场开发驱动联调时使用')
    a=parser.parse_args()
    if a.single_driver and a.count!=1:parser.error('单场驱动只接受一场')
    batch(a.policy,a.transfer,a.output,a.port,a.count,official=not a.single_driver)
if __name__=='__main__':main()
