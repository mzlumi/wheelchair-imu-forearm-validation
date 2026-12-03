"""Safe loader for WheelPoser-IMU pickles: only numpy/torch types allowed."""
import io, pickle, glob, os, re
import numpy as np
import torch

DATA = os.environ.get('WHEELPOSER_DATA') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'WheelPoser_Dataset', 'Dataset')

def _load_from_bytes(b):
    return torch.load(io.BytesIO(b), weights_only=True, map_location='cpu')

ALLOWED = {
    ('numpy.core.multiarray', '_reconstruct'): np.core.multiarray._reconstruct if hasattr(np, 'core') else None,
    ('numpy', 'ndarray'): np.ndarray,
    ('numpy', 'dtype'): np.dtype,
    ('torch._utils', '_rebuild_tensor_v2'): torch._utils._rebuild_tensor_v2,
    ('torch.storage', '_load_from_bytes'): _load_from_bytes,
    ('collections', 'OrderedDict'): __import__('collections').OrderedDict,
}

class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        key = (module, name)
        if key in ALLOWED and ALLOWED[key] is not None:
            return ALLOWED[key]
        if key == ('numpy.core.multiarray', '_reconstruct'):
            from numpy._core import multiarray
            return multiarray._reconstruct
        raise pickle.UnpicklingError(f'blocked global {module}.{name}')

def to_np(x):
    if isinstance(x, torch.Tensor):
        return x.detach().cpu().numpy()
    return np.asarray(x)

def load(path):
    with open(path, 'rb') as f:
        d = SafeUnpickler(f, encoding='latin1').load()
    return {k: (to_np(v) if isinstance(v, (torch.Tensor, np.ndarray, list)) else v) for k, v in d.items()}

def files():
    out = []
    for p in sorted(glob.glob(os.path.join(DATA, '*', 'S*', '*.pkl'))):
        grp, subj, fn = p.split(os.sep)[-3:]
        out.append(dict(path=p, group=grp, subject=subj, trial=fn[:-4]))
    return out
