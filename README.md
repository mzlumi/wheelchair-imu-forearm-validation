# Forearm IMUs During Manual Wheelchair Use, Checked Against Motion Capture

How well do two wrist-worn IMUs describe the forearms of someone pushing a manual wheelchair? I checked this on the open WheelPoser-IMU dataset (CMU, ASSETS 2024): 14 people, 2 of them full-time wheelchair users, 174 recordings and 167 minutes of four Movella DOT IMUs (head, both forearms, wheelchair axle) recorded together with Vicon motion capture fitted to the SMPL body model. The questions are the ones I meet in my B.Sc. thesis (a wireless IMU system validated against Vicon at Sharif University of Technology), moved to the upper limb of wheelchair users:

1. **Timing.** Is there a delay left between the IMU and motion-capture streams, and does it drift?
2. **Orientation.** How far is the forearm IMU orientation from the motion-capture forearm, and is the error in the tilt (which the accelerometer anchors) or in the heading (which depends on the magnetometer)?
3. **Push cycles.** Can push cycles be found from the forearm IMU as reliably as from motion capture, and do they line up with the wheelchair's own acceleration?

The dataset is not included here (see [Data](#data)). The repository holds the code, the figures, summary numbers and a 6-page report ([report/report.pdf](report/report.pdf)), but no data.

## Main results

| Question | Result |
|---|---|
| Residual delay | IMU trails motion capture by **16.8 ms** (median; IQR 16.3 to 17.2 ms), exactly **one frame at 60 Hz**, in all 14 participants, with no drift within recordings (median 1.1 ms per minute). Shifting the IMU one frame earlier lowers the orientation error in 87% of the trial-arm pairs (median RMSE 5.9 to 5.5 deg; 7.0 to 6.0 deg in the fastest quarter of frames). |
| Forearm orientation | Median RMSE per recording **5.9 deg** overall: tilt 4.1 deg, heading 3.7 deg. Propulsion 6.0 deg (able-bodied) and 7.4 deg (wheelchair users); turning in place 7.4 and 8.9 deg. |
| Forearm elevation, Bland-Altman | Bias **-0.1 deg**, 95% limits **-8.6 to +8.4 deg** (repeated measures, 14 subjects, 1 Hz samples). During propulsion: -8.1 to +8.3 deg. |
| Heading drift | Median 2.9 deg/min with the chair still, 5.0 deg/min during propulsion, **8.8 deg/min when turning in place**. The worst recording (wheelchair user S13, right arm) ends 75 deg off in heading. |
| Push cycles | Of 10,136 push events found from motion capture (both arms), **97%** are found from the IMU (precision **99%**). Cycle duration: bias 0 ms, 95% limits **-36 to +36 ms** (9,545 cycles, mean 1.13 s). |
| Chair acceleration check | Over 5,704 forward-push cycles, chair forward acceleration (from the axle IMU) is positive from about 4% to 65% of the cycle and peaks at 22%, so the detected event falls at the start of the push phase. |
| Reference quality | 323 single-frame jumps of more than 20 deg in the SMPL forearm (in 106 recordings, about 0.03% of frames); none in the IMU. |

## What this means for an upper-limb IMU study in wheelchair users

- **Tilt is good, heading is the weak point.** The elevation of the forearm agrees within about 8 deg, which is enough to follow the push pattern, but heading error grows with turning and in a few recordings becomes large. Heading-sensitive quantities (horizontal shoulder angles, hand path around the rim) need either a heading correction from another sensor (for example the chair IMU) or periodic resets in free-living recordings.
- **Push timing from the forearm alone is reliable.** Push count and cycle duration agree closely with motion capture, so push frequency, cycle time and their variability can be measured outside the lab with two wrist IMUs.
- **Check alignment even in a released, synchronized dataset.** The one-frame offset is small, but it is constant and it shows up in every timing result (event offsets of about 16 ms). In my thesis pilot, the same cross-correlation check found a hidden 0.80 s delay between the two systems.
- **The reference has errors too.** The SMPL fit has rare one-frame jumps; they barely change the RMSE but they matter for peak values and derivatives.

## Figures

**Residual delay.** Cross-correlation of the forearm angular velocity from the IMU and from the SMPL forearm, per recording (a) and in 20 s windows (b).

![lag](figures/fig1_lag.png)

**Orientation error.** Total, tilt and heading RMSE per recording by activity (a, median and IQR), Bland-Altman of forearm elevation during propulsion (b), and heading drift (c).

![orientation](figures/fig2_orientation.png)

**Example.** Right forearm of a wheelchair user during propulsion. The spike near 39.5 s is a one-frame jump in the SMPL fit, not in the IMU.

![trace](figures/fig3_example_trace.png)

**Push cycles.** Events from motion capture (blue) and IMU (red) on the forearm angle in the chair's sagittal plane (a), and the mean cycle with the chair's forward acceleration (b).

![push](figures/fig4_push_cycles.png)

**Cycle duration agreement** (Bland-Altman, 9,545 cycles).

![cycles](figures/fig5_cycle_bland_altman.png)

## Method

**Data as released.** Each recording gives the SMPL pose (24 joints, axis-angle) and, for each of the four IMUs, a 3x3 orientation matrix and gravity-free acceleration, at 60 Hz. The authors had already synchronized the streams (five arm raises at the start of each session), interpolated missing IMU packets, and calibrated each IMU to its body segment following DIP and TransPose, re-aligning the IMU orientations to the first SMPL frame of each session. By matching orientations I confirmed the IMU order: 0 left forearm, 1 right forearm, 2 head, 3 wheelchair (constant offset from the pelvis).

**Reference forearm.** Global segment orientations come from forward kinematics of the SMPL rotations along the kinematic tree (pelvis, spine, collar, shoulder, elbow). Only rotations are needed, so the SMPL model file is not used. The global frame is y-up.

**Activity groups.** From the chair IMU heading range and the translation: arm and trunk movements with the chair still (54 recordings), propulsion with the chair moving (95: forward, backward, circles, turns while moving), and turning in place or pivot turns (25).

**Aim 1, delay.** Global angular velocity from consecutive orientations for both systems; normalized cross-correlation of the 3D vectors over lags of plus or minus 0.5 s with parabolic sub-frame refinement. Recordings with a peak correlation below 0.6 (mostly still arms) are left out of the summary (73 of 348 trial-arm pairs). Drift is checked in 20 s windows with 10 s steps.

**Aim 2, orientation.** The error rotation is R_mocap R_imu^T. Its angle is the total error. The heading error is the twist of this rotation about the vertical; the tilt error is the angle between the vertical as seen in each segment frame, which does not depend on heading. Forearm elevation is the angle of the forearm long axis above the horizontal. Bland-Altman limits use the variance-components method for repeated measures with unequal numbers per subject (Bland and Altman, 2007) on samples taken once per second. Heading drift is the slope of a line fitted to heading error over each recording.

**Aim 3, push cycles.** The forearm angle in the chair's sagittal plane (forearm long axis against the chair's forward and vertical directions, with the chair heading from the axle IMU for both systems) is band-passed at 0.3 to 3 Hz. Cycle events are its minima (at least 0.45 s apart, prominence at least 4 deg or half the signal SD). IMU events are matched to motion-capture events within 0.25 s. The axle IMU's acceleration along the chair's horizontal heading, averaged over time-normalized cycles in which the chair moves forward (speed along its heading above 0.2 m/s, from the SMPL root translation), is an independent check of where the push phase lies.

## Limits

- The IMU calibration in the release was done with the motion capture itself (sensor-to-bone offsets and re-alignment to the first SMPL frame). Without motion capture, a functional or pose-based calibration would add its own error, so these numbers are a best case for calibration.
- The released orientations are the vendor's sensor-fusion output; the raw gyroscope, accelerometer and magnetometer signals are not in the release, so filters cannot be compared here.
- Only two of the 14 participants are full-time wheelchair users, and one of them (S13) has most of the large heading errors. Group differences are descriptive.
- The forearm sensors give no elbow angle on their own (there is no upper-arm IMU), so joint angles are not assessed.
- The SMPL fit is a model of the markers, not the bones, and it has occasional one-frame jumps.
- Activity labels are not in the release; the three groups come from the chair motion, so a few recordings may sit in the neighbouring group.

## Run it

```bash
python3.12 -m venv ~/.venvs/wheelposer
~/.venvs/wheelposer/bin/pip install -r requirements.txt
# put the extracted dataset at data/WheelPoser_Dataset/ or set WHEELPOSER_DATA to its Dataset folder
~/.venvs/wheelposer/bin/python -I code/analysis.py   # per-recording numbers -> results/
~/.venvs/wheelposer/bin/python -I code/figures.py    # statistics -> results/summary_stats.json, figures/
~/.venvs/wheelposer/bin/python -I code/quality.py    # one-frame jumps -> results/data_quality.json
```

The pickle files are opened with a loader that accepts only numpy and torch array types (`code/wp_load.py`), so no other code in a data file can run. A full run takes under two minutes on a laptop.

| File | Content |
|---|---|
| `code/wp_load.py` | safe loader and file list |
| `code/smpl_fk.py` | SMPL kinematic tree and global rotations |
| `code/analysis.py` | delay, orientation and push-cycle analysis per recording |
| `code/figures.py` | statistics (Bland-Altman with repeated measures, shift check) and figures |
| `code/quality.py` | one-frame jumps in either system |
| `results/summary_stats.json` | every number in this README |
| `results/per_trial_summary.csv`, `per_subject_summary.csv`, `push_cycles.csv`, `windowed_lags.csv` | summary numbers per recording, subject, cycle and window |

## Data

WheelPoser-IMU is available on request from the authors through the form linked in the [WheelPoser repository](https://github.com/axle-lab/WheelPoser). Its terms allow research use and do not allow redistribution, so no data are in this repository. Please cite the dataset paper:

Yunzhi Li, Vimal Mollyn, Kuang Yuan, and Patrick Carrington. 2024. WheelPoser: Sparse-IMU Based Body Pose Estimation for Wheelchair Users. In *The 26th International ACM SIGACCESS Conference on Computers and Accessibility (ASSETS '24)*. https://doi.org/10.1145/3663548.3675638

Thanks to Yunzhi Li for sharing the data.

## Author

Parmida Mazloomi, Department of Mechanical Engineering, Sharif University of Technology.
