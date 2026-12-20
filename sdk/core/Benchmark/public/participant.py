"""Isolated interpreter entry. Only for a user's own policy or an isolated
assessment computer. No cookies, credentials, judging secrets or paths are sent.
"""
from contextlib import redirect_stderr,redirect_stdout
from pathlib import Path
import importlib.util,sys,traceback,socket
def run():
    policy=Path(sys.argv[1]).resolve()
    log=Path(sys.argv[2]);port=int(sys.argv[3])
    slip=sys.argv[4]if len(sys.argv)>4 else ''
    sdk=Path(__file__).resolve().parent
    sys.argv=['entry.py'];sys.dont_write_bytecode=True
    with log.open('x',encoding='utf8')as f,redirect_stderr(f),redirect_stdout(f):
        try:
            sys.path.insert(0,str(sdk))
            import auv27
            sys.path.insert(0,str(policy))
            for name in ('sim','onboard','judge','shore','proctor','gateway'):
                if importlib.util.find_spec(name)is not None:raise RuntimeError('separate the client and judge paths')
            with socket.create_connection(('127.0.0.1',port),timeout=30.)as s:
                s.settimeout(None)
                if slip:auv27.send(s,dict(v=auv27.VERSION,trial=slip))
                from entry import Team
                auv27.interact(s,Team)
        except BaseException:
            traceback.print_exc(file=f)
            raise
if __name__=='__main__':run()
