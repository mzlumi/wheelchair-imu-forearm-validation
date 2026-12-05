"""Statistics and figures from the outputs of analysis.py (plus one pass over the data for the shift check).

Run:  ~/.venvs/wheelposer/bin/python -I code/figures.py
"""
import os, sys, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wp_load, smpl_fk as fk
from analysis import ARMS, FS

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RES, FIG = os.path.join(ROOT, 'results'), os.path.join(ROOT, 'figures')
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'figure.dpi': 150})
C_REF, C_IMU, C_ACC = '#1f4e79', '#d1495b', '#6a994e'
stats = {}

trials = pd.read_csv(os.path.join(RES, 'per_trial_summary.csv'))
cols = ['total_rmse', 'tilt_rmse', 'heading_rmse', 'elev_rmse', 'elev_bias', 'heading_slope_deg_per_min', 'lag_ms', 'lag_r']
long = pd.concat([trials.assign(arm=a)[['group', 'subject', 'trial', 'category', 'arm', 'duration_s'] + [f'{a}_{c}' for c in cols]]
                  .rename(columns={f'{a}_{c}': c for c in cols}) for a in 'LR'], ignore_index=True)

# ---------- 1. residual lag ----------
good = long[long.lag_r >= 0.6]
win = pd.read_csv(os.path.join(RES, 'windowed_lags.csv'))
stats['lag'] = dict(n_trial_arms=int(len(good)), n_excluded_low_r=int((long.lag_r < 0.6).sum()),
                    median_ms=float(good.lag_ms.median()), iqr_ms=[float(good.lag_ms.quantile(.25)), float(good.lag_ms.quantile(.75))],
                    frames=float(good.lag_ms.median() / (1000 / FS)),
                    per_subject_median_ms={s: round(float(v), 1) for s, v in good.groupby('subject').lag_ms.median().items()},
                    windowed_n=int(len(win)), windowed_median_ms=float(win.lag_ms.median()), windowed_sd_ms=float(win.lag_ms.std()))
# drift of lag within long trials: slope of lag vs time per trial-arm
sl = [np.polyfit(g.t_s, g.lag_ms, 1)[0] * 60 for _, g in win.groupby(['subject', 'trial', 'arm']) if len(g) >= 4]
stats['lag']['within_trial_slope_ms_per_min_median_abs'] = float(np.median(np.abs(sl)))

fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.6))
ax[0].hist(good.lag_ms, bins=np.arange(-5, 40, 1), color=C_IMU, alpha=.85)
ax[0].axvline(1000 / FS, color='k', ls='--', lw=.8); ax[0].text(1000 / FS + .8, ax[0].get_ylim()[1] * .9, '1 frame\n(16.7 ms)', fontsize=7)
ax[0].set(xlabel='IMU lag behind mocap (ms)', ylabel='trial x arm', title='a  Residual lag per recording')
for _, g in list(win.groupby(['subject', 'trial', 'arm']))[:40]:
    ax[1].plot(g.t_s, g.lag_ms, color='grey', lw=.6, alpha=.6)
ax[1].axhline(1000 / FS, color='k', ls='--', lw=.8)
ax[1].set(xlabel='time in recording (s)', ylabel='lag in 20 s window (ms)', title='b  Lag does not drift within a recording', ylim=(0, 35))
fig.tight_layout(); fig.savefig(os.path.join(FIG, 'fig1_lag.png')); plt.close(fig)

# ---------- shift check: does moving the IMU one frame earlier reduce the error? ----------
red = []
for f in wp_load.files():
    d = wp_load.load(f['path']); G = fk.global_rots(d['poses']); O = d['imu_ori'].astype(float)
    for arm, sp in ARMS.items():
        Ri, Rr = O[:, sp['imu']], G[:, sp['joint']]
        e0 = fk.rot_angle(Rr @ np.swapaxes(Ri, -1, -2))
        e1 = fk.rot_angle(Rr[:-1] @ np.swapaxes(Ri[1:], -1, -2))   # IMU sample t+1 paired with mocap t
        w = fk.rot_angle(np.swapaxes(Rr[:-1], -1, -2) @ Rr[1:])      # mocap forearm rotation per frame
        fast = w > np.quantile(w, .75)
        red.append(dict(trial=f['trial'], arm=arm, rmse0=np.sqrt(np.mean(e0[:-1] ** 2)), rmse1=np.sqrt(np.mean(e1 ** 2)),
                        fast0=np.sqrt(np.mean(e0[:-1][fast] ** 2)), fast1=np.sqrt(np.mean(e1[fast] ** 2))))
red = pd.DataFrame(red)
stats['shift_one_frame'] = dict(rmse_before_median=float(red.rmse0.median()), rmse_after_median=float(red.rmse1.median()),
                                fast_quartile_before_median=float(red.fast0.median()), fast_quartile_after_median=float(red.fast1.median()),
                                share_improved=float((red.rmse1 < red.rmse0).mean()))

# ---------- 2. orientation agreement ----------
cat_order = ['arm/trunk (static chair)', 'propulsion (moving)', 'turn in place / pivot']
tab = long.groupby(['category', 'group'])[['total_rmse', 'tilt_rmse', 'heading_rmse', 'elev_rmse']].median().round(1)
stats['orientation_median_rmse_deg'] = {f'{c} | {g}': r.to_dict() for (c, g), r in tab.iterrows()}
stats['orientation_overall_median_rmse_deg'] = long[['total_rmse', 'tilt_rmse', 'heading_rmse', 'elev_rmse']].median().round(1).to_dict()
long['abs_drift'] = long.heading_slope_deg_per_min.abs()
stats['heading_drift_abs_deg_per_min_median'] = long.groupby('category').abs_drift.median().round(1).to_dict()
worst = long.sort_values('total_rmse', ascending=False).head(6)[['subject', 'trial', 'arm', 'category', 'total_rmse', 'heading_rmse', 'tilt_rmse']]
stats['worst_recordings'] = worst.round(1).to_dict(orient='records')

# Bland-Altman with repeated measures (Bland & Altman 2007, variance components, unequal n per subject)
ba = pd.read_csv(os.path.join(RES, '_ba_1hz.csv'))


def ba_repeated(df):
    g = df.groupby('subject')['diff']
    n_i, m_i = g.size(), g.mean()
    N, k = len(df), len(n_i)
    ss_w = ((df['diff'] - df['subject'].map(m_i)) ** 2).sum()
    msw = ss_w / (N - k)
    msb = (n_i * (m_i - df['diff'].mean()) ** 2).sum() / (k - 1)
    n0 = (N - (n_i ** 2).sum() / N) / (k - 1)
    s2b = max(0.0, (msb - msw) / n0)
    sd = np.sqrt(s2b + msw)
    bias = df['diff'].mean()
    return dict(bias=float(bias), sd=float(sd), loa=[float(bias - 1.96 * sd), float(bias + 1.96 * sd)], n_samples=int(N), n_subjects=int(k))


stats['bland_altman_elevation'] = {c: ba_repeated(ba[ba.category == c]) for c in cat_order}
stats['bland_altman_elevation']['all'] = ba_repeated(ba)

fig, ax = plt.subplots(1, 3, figsize=(7.4, 2.7), gridspec_kw=dict(width_ratios=[1.3, 1, 1]))
x = np.arange(len(cat_order)); wdt = .25
for i, (m, lab, col) in enumerate([('total_rmse', 'total', '#444'), ('tilt_rmse', 'tilt (inclination)', C_REF), ('heading_rmse', 'heading (about vertical)', C_IMU)]):
    med = [long[long.category == c][m].median() for c in cat_order]
    q1 = [long[long.category == c][m].quantile(.25) for c in cat_order]
    q3 = [long[long.category == c][m].quantile(.75) for c in cat_order]
    ax[0].bar(x + (i - 1) * wdt, med, wdt, color=col, label=lab, yerr=[np.subtract(med, q1), np.subtract(q3, med)], capsize=2, error_kw=dict(lw=.6))
ax[0].set_xticks(x); ax[0].set_xticklabels(['arm/trunk', 'propulsion', 'turn in\nplace'])
ax[0].set(ylabel='RMSE per recording (deg)', title='a  Forearm orientation error'); ax[0].legend(fontsize=6.5, frameon=False)
s = ba[ba.category == 'propulsion (moving)'].sample(4000, random_state=0)
r = stats['bland_altman_elevation']['propulsion (moving)']
ax[1].scatter(s['mean'], s['diff'], s=2, alpha=.25, color=C_REF, lw=0)
for y, ls in [(r['bias'], '-'), (r['loa'][0], '--'), (r['loa'][1], '--')]:
    ax[1].axhline(y, color='k', ls=ls, lw=.8)
ax[1].text(s['mean'].max(), r['loa'][1] + .5, f"+{r['loa'][1]:.1f}", ha='right', fontsize=7)
ax[1].text(s['mean'].max(), r['loa'][0] - 2.2, f"{r['loa'][0]:.1f}", ha='right', fontsize=7)
ax[1].set(xlabel='mean forearm elevation (deg)', ylabel='IMU - mocap (deg)', title='b  Bland-Altman, propulsion', ylim=(-25, 25))
dr = [long[long.category == c].abs_drift for c in cat_order]
ax[2].boxplot(dr, tick_labels=['arm/\ntrunk', 'propul-\nsion', 'turn in\nplace'], showfliers=False, widths=.5)
ax[2].set(ylabel='|heading drift| (deg/min)', title='c  Heading drift')
fig.tight_layout(); fig.savefig(os.path.join(FIG, 'fig2_orientation.png')); plt.close(fig)

ex = json.load(open(os.path.join(RES, '_examples.json')))
o = ex['orient']
fig, ax = plt.subplots(2, 1, figsize=(7.2, 3.6), sharex=True)
ax[0].plot(o['t'], o['el_r'], color=C_REF, lw=1, label='mocap (SMPL forearm)'); ax[0].plot(o['t'], o['el_i'], color=C_IMU, lw=1, ls='--', label='forearm IMU')
ax[0].set(ylabel='elevation (deg)', title=f"Right forearm during propulsion, wheelchair user ({o['subject']}, recording {o['trial']})"); ax[0].legend(fontsize=7, frameon=False, ncol=2)
ax[1].plot(o['t'], o['tilt'], color=C_REF, lw=.9, label='tilt error'); ax[1].plot(o['t'], np.abs(o['head']), color=C_IMU, lw=.9, label='|heading error|')
ax[1].set(xlabel='time (s)', ylabel='error (deg)'); ax[1].legend(fontsize=7, frameon=False, ncol=2)
fig.tight_layout(); fig.savefig(os.path.join(FIG, 'fig3_example_trace.png')); plt.close(fig)

# ---------- 3. push cycles ----------
p = trials[trials.category == 'propulsion (moving)']
push = {}
for a in 'LR':
    ref, imu, m = int(p[f'{a}_push_ref'].sum()), int(p[f'{a}_push_imu'].sum()), int(p[f'{a}_push_matched'].sum())
    dcount = (p[f'{a}_push_imu'] - p[f'{a}_push_ref'])
    push[a] = dict(ref_events=ref, imu_events=imu, matched=m, sensitivity=m / ref, precision=m / imu,
                   event_offset_ms_mean_of_trials=float(p[f'{a}_event_dt_mean_ms'].mean()),
                   event_sd_ms_median_of_trials=float(p[f'{a}_event_dt_sd_ms'].median()),
                   count_diff_per_trial_mean=float(dcount.mean()), count_diff_per_trial_max_abs=int(dcount.abs().max()))
cyc = pd.read_csv(os.path.join(RES, 'push_cycles.csv'))
dc = (cyc.imu_s - cyc.ref_s) * 1000
push['cycles'] = dict(n=int(len(cyc)), n_recordings=int(cyc.groupby(['subject', 'trial']).ngroups), mean_cycle_s=float(cyc.ref_s.mean()),
                      sd_cycle_s=float(cyc.ref_s.std()), bias_ms=float(dc.mean()),
                      loa_ms=[float(dc.mean() - 1.96 * dc.std()), float(dc.mean() + 1.96 * dc.std())],
                      r=float(np.corrcoef(cyc.ref_s, cyc.imu_s)[0, 1]),
                      push_rate_per_min_by_group={g: float(60 / v) for g, v in cyc.groupby('group').ref_s.mean().items()})
pp = json.load(open(os.path.join(RES, '_push_phase.json')))
A = np.array([q['acc_profile'] for q in pp]); TH = np.array([q['th_profile'] for q in pp])
push['chair_acc_cycle'] = dict(n_cycles=int(len(A)), phase_of_peak_forward_acc_pct=float(np.argmax(A.mean(0)) / 49 * 100),
                               phase_of_min_forward_acc_pct=float(np.argmin(A.mean(0)) / 49 * 100),
                               positive_acc_between_pct=[float(i / 49 * 100) for i in np.where(np.diff(np.sign(A.mean(0))) != 0)[0]],
                               cycles_used='forward pushing only (chair speed along its heading > 0.2 m/s)')
stats['push'] = push

pe = ex['push']
fig, ax = plt.subplots(1, 2, figsize=(7.4, 2.8), gridspec_kw=dict(width_ratios=[1.7, 1]))
ax[0].plot(pe['t'], pe['th_r'], color=C_REF, lw=1, label='mocap')
ax[0].plot(pe['t'], pe['th_i'], color=C_IMU, lw=1, ls='--', label='IMU')
y0 = min(min(pe['th_r']), min(pe['th_i']))
ax[0].plot(pe['ev_r'], [y0 - 4] * len(pe['ev_r']), '^', color=C_REF, ms=4)
ax[0].plot(pe['ev_i'], [y0 - 8] * len(pe['ev_i']), '^', color=C_IMU, ms=4)
ax[0].set(xlabel='time (s)', ylabel='forearm angle in chair\nsagittal plane (deg)', title=f"a  Push cycles, wheelchair user ({pe['subject']})")
ax[0].legend(fontsize=7, frameon=False, loc='upper right')
ph = np.linspace(0, 100, 50)
ax[1].plot(ph, TH.mean(0), color=C_REF, lw=1.2, label='forearm angle (band-passed)')
ax2 = ax[1].twinx(); ax2.plot(ph, A.mean(0), color=C_ACC, lw=1.2); ax2.set_ylabel('chair forward acc. (m/s$^2$)', color=C_ACC)
ax2.spines['top'].set_visible(False)
ax[1].set(xlabel='% of cycle (mocap events)', ylabel='deg', title=f'b  Mean forward-push cycle, n={len(A)}')
fig.tight_layout(); fig.savefig(os.path.join(FIG, 'fig4_push_cycles.png')); plt.close(fig)

fig, ax = plt.subplots(figsize=(3.4, 2.8))
ax.scatter((cyc.ref_s + cyc.imu_s) / 2, dc, s=2, alpha=.2, color=C_REF, lw=0)
c = push['cycles']
for y, ls in [(c['bias_ms'], '-'), (c['loa_ms'][0], '--'), (c['loa_ms'][1], '--')]:
    ax.axhline(y, color='k', ls=ls, lw=.8)
ax.set(xlabel='mean cycle duration (s)', ylabel='IMU - mocap (ms)', title='Push-cycle duration agreement', ylim=(-150, 150))
fig.tight_layout(); fig.savefig(os.path.join(FIG, 'fig5_cycle_bland_altman.png')); plt.close(fig)

# per-subject table for the README
subj = long.groupby(['group', 'subject']).agg(recordings=('trial', 'nunique'), minutes=('duration_s', lambda v: v.sum() / 2 / 60),
                                             total_rmse=('total_rmse', 'median'), tilt_rmse=('tilt_rmse', 'median'),
                                             heading_rmse=('heading_rmse', 'median'), lag_ms=('lag_ms', 'median')).round(1)
subj.to_csv(os.path.join(RES, 'per_subject_summary.csv'))
stats['dataset'] = dict(recordings=int(len(trials)), subjects=int(trials.subject.nunique()), minutes=float(trials.duration_s.sum() / 60),
                        by_category={k: int(v) for k, v in trials.category.value_counts().items()})
with open(os.path.join(RES, 'summary_stats.json'), 'w') as fh:
    json.dump(stats, fh, indent=2, default=float)
print(json.dumps(stats, indent=1, default=float))
