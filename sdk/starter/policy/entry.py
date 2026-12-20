"""Minimal open-loop exercise. Only replays the operator's AB segment.
No real deployment or simulator state is used. Extend the class for the
outbound and inbound salvage segments, observations, and physical grasp.
"""
from auv27 import Pilot,Command,Reply
from bisect import bisect_right

class Team(Pilot):
    def __init__(self,plan,t0,vehicle):
        super().__init__(plan,t0,vehicle)
        tape=plan['courses']['AB']['tape']
        self.rows=tape['samples']
        self.column={k:i for i,k in enumerate(tape['columns'])}
        self.seconds=[v[self.column['t']] for v in self.rows]
        self.task=plan['order'].index('AB')
        self.first=None
        self.example_pixel=None
    def ready(self):
        return Reply(task=self.task,phase='before',need_s=self.seconds[-1])
    def enter(self,m):
        self.first=m.t
        return Reply(task=self.task,phase='entry',image=True)
    def step(self,m,bgr):
        if bgr is not None:
            # An optional immutable frame. The following line is sufficient
            # to read the middle pixel without importing a vision package.
            i=3*(90*320+160)
            self.example_pixel=tuple(bgr[i:i+3])
        elapsed=m.t-self.first
        if elapsed>=self.seconds[-1]:
            return Reply(Command.end(),done=True,task=self.task,phase='finished')
        index=max(0,bisect_right(self.seconds,elapsed)-1)
        sample={k:self.rows[index][self.column[k]] for k in ('surge','heading','depth','pitch','turn')}
        # Capture is asynchronous. Renew the request while waiting, keep
        # replaying independently and stop requesting after the first frame.
        return Reply(Command(**sample),task=self.task,phase='replay',image=self.example_pixel is None)
