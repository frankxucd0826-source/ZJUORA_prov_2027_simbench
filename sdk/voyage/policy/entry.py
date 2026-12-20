"""公开练习用例。按下发顺序跑完各段，演示相机、合爪与岸上交接。
只使用 SDK 公开观测。演示假设不能用于实艇或证明抓取成功。
"""
from bisect import bisect_right
from dataclasses import replace
from math import pi
import cv2
import numpy as np
from auv27 import Command, Pilot, Reply


class Replay:
    def __init__(self, course):
        tape = course['tape']
        columns = tape['columns']
        rows = (dict(zip(columns, row)) for row in tape['samples'])
        self.times, self.commands = [], []
        for row in rows:
            self.times.append(row['t'])
            self.commands.append(Command(**{
                k: row[k] for k in ('surge', 'heading', 'depth', 'pitch', 'turn')
            }))
        self.duration = self.times[-1]

    def at(self, seconds):
        return self.commands[max(0, bisect_right(self.times, seconds) - 1)]


def centre(bgr):
    """把画面中面积最大的近圆轮廓当作候选。可能误认气泡或水草。"""
    img = np.frombuffer(bgr, np.uint8).reshape(180, 320, 3)
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edge = cv2.Canny(cv2.GaussianBlur(grey, (5, 5), 0), 30, 90)
    contours, _ = cv2.findContours(edge, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    best, offset = 20., None
    for c in contours:
        area = cv2.contourArea(c)
        if area <= best:
            continue
        (x, _), radius = cv2.minEnclosingCircle(c)
        if area > 0.6 * pi * radius**2:
            best, offset = area, (x - 159.5) / 160
    return offset


class Team(Pilot):
    # 这是练习用的一套固定动作，不按题号、艇型或水况换参数。
    approach, closing, reverse = 5., 1., 2.
    landing_speed, landing_length = 0.15, 1.5

    def __init__(self, plan, t0, vehicle):
        super().__init__(plan, t0, vehicle)
        self.order = plan['order']
        self.legs = {k: Replay(v) for k, v in plan['courses'].items()}
        self.index = 0
        self.surface = vehicle['top'] - 0.008
        self.landing = self.landing_length / self.landing_speed

    def ready(self):
        self.key = self.order[self.index]
        self.out = self.legs['AB' if self.key == 'AB' else self.key + '_GO']
        self.back = None if self.key == 'AB' else self.legs[self.key + '_BACK']
        need = self.out.duration + self.landing
        if self.back:
            need += self.approach + self.closing + self.reverse + self.back.duration
        return Reply(task=self.index, phase='before', need_s=need)

    def enter(self, m):
        self.start = m.t
        self.aim = self.out.commands[-1].heading
        self.frames = self.hints = 0
        print('BEGIN', self.index, self.key, round(m.t, 2), flush=True)
        return Reply(task=self.index, phase='entry')

    def advance(self, m, ashore):
        print('REPLAY', self.key, 'frames', self.frames, 'candidates', self.hints, flush=True)
        if self.index + 1 == len(self.order):
            return Reply(None if ashore else Command.end(), task=self.index, phase='finished', done=True)
        self.index += 1
        next_leg = self.ready()
        if ashore:
            return next_leg  # 再次入水时由 SDK 调 enter
        self.enter(m)        # 巡航或空返后继续，不会收到第二次入水通知
        return self.step(m, None)

    def unloaded(self, m):
        print('ON_DECK', self.index, round(m.t, 2), flush=True)
        return self.advance(m, True)

    def step(self, m, bgr):
        elapsed = m.t - self.start
        if elapsed < self.out.duration:
            return Reply(self.out.at(elapsed), task=self.index, phase='outbound',
                         image=self.back is not None and elapsed >= self.out.duration - 0.3)
        t = elapsed - self.out.duration
        last = self.out.commands[-1]
        if self.back:
            if t < self.approach:
                if bgr is not None:
                    self.frames += 1
                    x = centre(bgr)
                    if x is not None:
                        self.hints += 1
                        self.aim = (m.yaw + 0.30*x + pi) % (2*pi) - pi
                return Reply(Command(0.10, self.aim, last.depth), image=True,
                             task=self.index, phase='approach')
            t -= self.approach
            # 轮廓只触发尝试，既不确认持物，也不产生交物分。
            grip = 1000 if self.hints else 0
            if t < self.closing + self.reverse:
                surge = 0. if t < self.closing else -0.10
                return Reply(Command(surge, self.aim, last.depth, grip=grip,
                                     magnet=bool(grip and t < self.closing)),
                             task=self.index, phase='pick')
            t -= self.closing + self.reverse
            if t < self.back.duration:
                return Reply(replace(self.back.at(t), grip=grip), task=self.index, phase='return')
            t -= self.back.duration
            last = self.back.commands[-1]
        else:
            grip = 0
        # 实际提离会触发 unloaded。没有交接事件，不把请求记为成功。
        if t < self.landing:
            cmd = Command(self.landing_speed, last.heading, self.surface, grip=grip)
            return Reply(cmd, task=self.index, phase='dock' if grip else 'home', dock=bool(grip))
        return self.advance(m, False)

    def close(self):
        print('END', self.index, self.key, 'frames', getattr(self, 'frames', 0), flush=True)
