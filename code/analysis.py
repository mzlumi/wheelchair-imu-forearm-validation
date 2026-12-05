"""WheelPoser-IMU: forearm IMU vs motion capture (SMPL) agreement during wheelchair use.

Run:  ~/.venvs/wheelposer/bin/python -I code/analysis.py
Writes per-trial summary numbers to results/ (no raw data) and figures to figures/.
"""
import os, sys, json
import numpy as np
import pandas as pd
from scipy import signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wp_load
import smpl_fk as fk

FS = 60.0
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RES = os.path.join(ROOT, 'results'); os.makedirs(RES, exist_ok=True)
UP = np.array([0.0, 1.0, 0.0])          # SMPL/AMASS global frame used here is y-up
ARMS = {'L': dict(imu=0, joint=18, axis=np.array([1.0, 0, 0])),   # SMPL left forearm points +x
        'R': dict(imu=1, joint=19, axis=np.array([-1.0, 0, 0]))}  # right forearm points -x
MAXLAG = 30                              # +-0.5 s search for residual lag


# ---------- rotation helpers ----------
def log_vec(R):
    """Rotation matrices (...,3,3) -> rotation vectors (...,3)."""
    ang = np.radians(fk.rot_angle(R))[..., None]
    v = np.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1)
    s = np.sin(ang)
    out = np.where(s > 1e-8, v * ang / (2 * np.maximum(s, 1e-8)), v / 2)
    near_pi = ang[..., 0] > np.pi - 1e-3          # axis from the symmetric part when sin(angle) ~ 0
    if np.any(near_pi):
        B = (R[near_pi] + np.eye(3)) / 2
        col = np.argmax(np.diagonal(B, axis1=-2, axis2=-1), -1)
        ax = B[np.arange(len(B)), :, col]
        ax /= np.linalg.norm(ax, axis=-1, keepdims=True)
        out[near_pi] = ax * ang[near_pi]
    return out


def ang_vel_global(R):
    """Global-frame angular velocity (rad/s), length T (last sample repeated)."""
    w = log_vec(R[1:] @ np.swapaxes(R[:-1], -1, -2)) * FS
    return np.vstack([w, w[-1:]])


def heading_tilt_split(E):
    """Signed heading error (deg): the twist about the vertical of error rotation E (global frame).
    The heading-free part is measured separately by tilt_error()."""
    q_w = np.sqrt(np.clip(1 + np.trace(E, axis1=-2, axis2=-1), 1e-12, None)) / 2
    q_v = np.stack([E[..., 2, 1] - E[..., 1, 2], E[..., 0, 2] - E[..., 2, 0], E[..., 1, 0] - E[..., 0, 1]], -1) / (4 * q_w[..., None])
    twist = np.degrees(2 * np.arctan2(q_v @ UP, q_w))
    twist = (twist + 180) % 360 - 180
    return twist


def tilt_error(R_imu, R_ref):
    """Angle between the vertical as seen in each segment frame (deg): the heading-free part."""
    g_imu = np.einsum('tji,j->ti', R_imu, UP)
    g_ref = np.einsum('tji,j->ti', R_ref, UP)
    return np.degrees(np.arccos(np.clip(np.sum(g_imu * g_ref, -1), -1, 1)))


def elevation(R, axis):
    a = R @ axis
    return np.degrees(np.arcsin(np.clip(a[:, 1], -1, 1)))


# ---------- aim 1: residual lag ----------
def xcorr_lag(a, b, maxlag=MAXLAG):
    """Lag (frames) that best aligns b to a; positive = b (IMU) lags a (mocap). Vectors (T,3)."""
    a = a - a.mean(0); b = b - b.mean(0)
    lags = np.arange(-maxlag, maxlag + 1)
    T = len(a)
    c = []                            # a[t] vs b[t+k]
    for k in lags:
        if k >= 0:
            c.append(np.sum(a[:T - k] * b[k:]))
        else:
            c.append(np.sum(a[-k:] * b[:T + k]))
    c = np.array(c) / (np.sqrt(np.sum(a * a) * np.sum(b * b)) + 1e-12)
    i = int(np.argmax(c))
    if 0 < i < len(c) - 1:            # parabolic sub-frame refinement
        y0, y1, y2 = c[i - 1], c[i], c[i + 1]
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    else:
        d = 0.0
    return (lags[i] + d), c[i]


def windowed_lags(a, b, win=20.0, step=10.0):
    n, s = int(win * FS), int(step * FS)
    out = []
    for st in range(0, len(a) - n + 1, s):
        lag, r = xcorr_lag(a[st:st + n], b[st:st + n])
        if r > 0.5:
            out.append(((st + n / 2) / FS, lag / FS * 1000))
    return out


# ---------- aim 3: push cycles ----------
def chair_frame_angle(R_seg, axis, R_chair):
    """Forearm angle in the chair's sagittal plane (deg): atan2(up, forward) of the forearm axis,
    using the chair IMU heading (chair local z = forward) for both IMU and mocap."""
    a = R_seg @ axis
    fwd = R_chair[:, :, 2].copy(); fwd[:, 1] = 0
    fwd /= np.linalg.norm(fwd, axis=1, keepdims=True) + 1e-12
    return np.degrees(np.arctan2(a[:, 1], np.sum(a * fwd, 1)))


BP = signal.butter(2, [0.3, 3.0], btype='band', fs=FS, output='sos')


def push_events(theta):
    """Cycle events = minima of the band-passed sagittal forearm angle (forearm pointing most steeply
    down), at least 0.45 s apart, prominence from the signal spread. The chair-acceleration check in
    main() places this event at the start of the push phase."""
    x = signal.sosfiltfilt(BP, theta)
    prom = max(4.0, 0.5 * np.std(x))
    pk, _ = signal.find_peaks(-x, distance=int(0.45 * FS), prominence=prom)
    return pk, x


def match_events(ref, test, tol=int(0.25 * FS)):
    used = set(); pairs = []
    for r in ref:
        cand = [t for t in test if abs(t - r) <= tol and t not in used]
        if cand:
            t = min(cand, key=lambda t: abs(t - r)); used.add(t); pairs.append((r, t))
    return pairs


# ---------- main ----------
def categorize(yaw_range, trans_range):
    if yaw_range < 60:
        return 'arm/trunk (static chair)'
    if trans_range < 2.0:
        return 'turn in place / pivot'
    return 'propulsion (moving)'


def main():
    files = wp_load.files()
    trials, lag_win, ba_rows, cyc_rows, push_phase = [], [], [], [], []
    examples = {}
    for f in files:
        d = wp_load.load(f['path'])
        G = fk.global_rots(d['poses'])
        O = d['imu_ori'].astype(np.float64)
        acc = d['imu_acc'].astype(np.float64)
        T = len(G)
        C = O[:, 3]
        fwd = C[:, :, 2]
        yaw = np.unwrap(np.arctan2(fwd[:, 0], fwd[:, 2]))
        trans = d['trans']
        cat = categorize(np.degrees(np.ptp(yaw)), np.ptp(trans[:, [0, 2]], 0).max())
        row = dict(group=f['group'], subject=f['subject'], trial=f['trial'], duration_s=T / FS, category=cat)
        for arm, spec in ARMS.items():
            Ri, Rr = O[:, spec['imu']], G[:, spec['joint']]
            # aim 1
            wi, wr = ang_vel_global(Ri), ang_vel_global(Rr)
            lag, r = xcorr_lag(wr, wi)
            row[f'{arm}_lag_ms'] = lag / FS * 1000; row[f'{arm}_lag_r'] = r
            if cat != 'arm/trunk (static chair)' and T / FS >= 40:
                for t, l in windowed_lags(wr, wi):
                    lag_win.append(dict(subject=f['subject'], trial=f['trial'], arm=arm, t_s=t, lag_ms=l))
            # aim 2
            E = Rr @ np.swapaxes(Ri, -1, -2)
            tot = fk.rot_angle(E)
            head = heading_tilt_split(E)
            tilt = tilt_error(Ri, Rr)
            el_i, el_r = elevation(Ri, spec['axis']), elevation(Rr, spec['axis'])
            row[f'{arm}_total_rmse'] = float(np.sqrt(np.mean(tot ** 2)))
            row[f'{arm}_tilt_rmse'] = float(np.sqrt(np.mean(tilt ** 2)))
            row[f'{arm}_heading_rmse'] = float(np.sqrt(np.mean(head ** 2)))
            row[f'{arm}_elev_rmse'] = float(np.sqrt(np.mean((el_i - el_r) ** 2)))
            row[f'{arm}_elev_bias'] = float(np.mean(el_i - el_r))
            row[f'{arm}_heading_start'] = float(np.mean(head[:int(5 * FS)]))
            row[f'{arm}_heading_end'] = float(np.mean(head[-int(5 * FS):]))
            sl = np.polyfit(np.arange(T) / FS / 60, head, 1)[0]
            row[f'{arm}_heading_slope_deg_per_min'] = float(sl)
            for k in range(0, T, int(FS)):           # 1 Hz samples for Bland-Altman
                ba_rows.append(dict(subject=f['subject'], group=f['group'], category=cat, arm=arm,
                                    mean=(el_i[k] + el_r[k]) / 2, diff=el_i[k] - el_r[k]))
            # aim 3
            if cat == 'propulsion (moving)':
                th_i = chair_frame_angle(Ri, spec['axis'], C)
                th_r = chair_frame_angle(Rr, spec['axis'], C)
                ev_r, xr = push_events(th_r)
                ev_i, xi = push_events(th_i)
                pairs = match_events(ev_r, ev_i)
                row[f'{arm}_push_ref'] = len(ev_r); row[f'{arm}_push_imu'] = len(ev_i); row[f'{arm}_push_matched'] = len(pairs)
                if pairs:
                    dt = np.array([(t - r) / FS * 1000 for r, t in pairs])
                    row[f'{arm}_event_dt_mean_ms'] = float(dt.mean()); row[f'{arm}_event_dt_sd_ms'] = float(dt.std())
                for (r0, t0), (r1, t1) in zip(pairs[:-1], pairs[1:]):
                    cr, ci = (r1 - r0) / FS, (t1 - t0) / FS
                    if cr < 3.0:
                        cyc_rows.append(dict(subject=f['subject'], group=f['group'], trial=f['trial'], arm=arm,
                                             ref_s=cr, imu_s=ci))
                # independent check: chair forward acceleration over the cycle (from the chair IMU)
                fwd_h = fwd.copy(); fwd_h[:, 1] = 0
                fwd_h /= np.linalg.norm(fwd_h, axis=1, keepdims=True) + 1e-12
                a_f = signal.sosfiltfilt(BP, np.sum(acc[:, 3] * fwd_h, 1))
                v_f = np.sum(np.gradient(trans, 1 / FS, axis=0) * fwd_h, 1)     # chair speed along its heading
                for r0, r1 in zip(ev_r[:-1], ev_r[1:]):
                    if (r1 - r0) / FS < 3.0 and v_f[r0:r1].mean() > 0.2:        # forward pushing only
                        seg = a_f[r0:r1]; th_seg = xr[r0:r1]
                        push_phase.append(dict(subject=f['subject'], arm=arm,
                                               acc_profile=np.interp(np.linspace(0, len(seg) - 1, 50), np.arange(len(seg)), seg).tolist(),
                                               th_profile=np.interp(np.linspace(0, len(seg) - 1, 50), np.arange(len(seg)), th_seg).tolist()))
                if arm == 'R' and f['group'] == 'WU' and 'push' not in examples and T / FS > 50:
                    sl_ = slice(int(10 * FS), int(25 * FS))
                    examples['push'] = dict(trial=f['trial'], subject=f['subject'], t=(np.arange(T)[sl_] / FS).tolist(),
                                            th_r=th_r[sl_].tolist(), th_i=th_i[sl_].tolist(),
                                            ev_r=[int(e) / FS for e in ev_r if sl_.start <= e < sl_.stop],
                                            ev_i=[int(e) / FS for e in ev_i if sl_.start <= e < sl_.stop],
                                            acc=a_f[sl_].tolist())
            if arm == 'R' and f['group'] == 'WU' and cat == 'propulsion (moving)' and 'orient' not in examples and T / FS > 50:
                sl_ = slice(int(10 * FS), int(40 * FS))
                examples['orient'] = dict(trial=f['trial'], subject=f['subject'], t=(np.arange(T)[sl_] / FS).tolist(),
                                          el_i=el_i[sl_].tolist(), el_r=el_r[sl_].tolist(),
                                          tilt=tilt[sl_].tolist(), head=head[sl_].tolist(),
                                          w_i=np.linalg.norm(wi, axis=1)[sl_].tolist(), w_r=np.linalg.norm(wr, axis=1)[sl_].tolist())
        trials.append(row)
        print(f['subject'], f['trial'], cat, f"lagL {row['L_lag_ms']:.1f} ms  totR {row['R_total_rmse']:.1f}", flush=True)

    pd.DataFrame(trials).to_csv(os.path.join(RES, 'per_trial_summary.csv'), index=False, float_format='%.3f')
    pd.DataFrame(lag_win).to_csv(os.path.join(RES, 'windowed_lags.csv'), index=False, float_format='%.3f')
    pd.DataFrame(cyc_rows).to_csv(os.path.join(RES, 'push_cycles.csv'), index=False, float_format='%.4f')
    ba = pd.DataFrame(ba_rows)
    ba.to_csv(os.path.join(RES, '_ba_1hz.csv'), index=False, float_format='%.3f')   # gitignored (derived per-second data)
    with open(os.path.join(RES, '_examples.json'), 'w') as fh:
        json.dump(examples, fh)
    with open(os.path.join(RES, '_push_phase.json'), 'w') as fh:
        json.dump(push_phase, fh)


if __name__ == '__main__':
    main()
