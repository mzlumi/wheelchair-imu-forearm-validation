"""Data-quality check: one-frame jumps in the SMPL (mocap) forearm and in the IMU forearm.
Run: ~/.venvs/wheelposer/bin/python -I code/quality.py"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wp_load, smpl_fk as fk
from analysis import ARMS
out = dict(frames=0, smpl_glitches=0, imu_glitches=0, recordings_with_smpl_glitch=0)
for f in wp_load.files():
    d = wp_load.load(f['path']); G = fk.global_rots(d['poses']); O = d['imu_ori'].astype(float)
    out['frames'] += len(G); hit = False
    for arm, sp in ARMS.items():
        for R, key in [(G[:, sp['joint']], 'smpl_glitches'), (O[:, sp['imu']], 'imu_glitches')]:
            step = fk.rot_angle(np.swapaxes(R[:-1], -1, -2) @ R[1:])
            skip = fk.rot_angle(np.swapaxes(R[:-2], -1, -2) @ R[2:])
            g = (step[:-1] > 20) & (skip < 10)          # out and straight back within one frame
            out[key] += int(g.sum())
            hit |= key == 'smpl_glitches' and g.any()
    out['recordings_with_smpl_glitch'] += int(hit)
out['note'] = 'glitch = forearm orientation jumps >20 deg for exactly one frame (next frame within 10 deg of the previous one)'
json.dump(out, open(os.path.join(os.path.dirname(__file__), '..', 'results', 'data_quality.json'), 'w'), indent=2)
print(out)
