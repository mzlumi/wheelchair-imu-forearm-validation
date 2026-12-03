"""Global segment orientations from SMPL axis-angle poses (no SMPL model file needed)."""
import numpy as np
PARENTS = [-1,0,0,0,1,2,3,4,5,6,7,8,9,9,9,12,13,14,16,17,18,19,20,21]
NAMES = ['pelvis','l_hip','r_hip','spine1','l_knee','r_knee','spine2','l_ankle','r_ankle','spine3','l_foot','r_foot','neck','l_collar','r_collar','head','l_shoulder','r_shoulder','l_elbow','r_elbow','l_wrist','r_wrist','l_hand','r_hand']

def aa2mat(aa):
    aa = np.asarray(aa, dtype=np.float64)
    th = np.linalg.norm(aa, axis=-1, keepdims=True)
    k = aa / np.maximum(th, 1e-12)
    K = np.zeros(aa.shape[:-1] + (3, 3))
    K[..., 0, 1], K[..., 0, 2] = -k[..., 2], k[..., 1]
    K[..., 1, 0], K[..., 1, 2] = k[..., 2], -k[..., 0]
    K[..., 2, 0], K[..., 2, 1] = -k[..., 1], k[..., 0]
    th = th[..., None]
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K

def global_rots(poses):
    """poses (T,24,3) axis-angle -> (T,24,3,3) global rotations."""
    L = aa2mat(poses)
    G = np.zeros_like(L)
    for j, p in enumerate(PARENTS):
        G[:, j] = L[:, j] if p < 0 else G[:, p] @ L[:, j]
    return G

def rot_angle(R):
    c = (np.trace(R, axis1=-2, axis2=-1) - 1) / 2
    return np.degrees(np.arccos(np.clip(c, -1, 1)))
