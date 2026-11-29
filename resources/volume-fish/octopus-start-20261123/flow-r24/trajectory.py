"""Solve time-continuous material trajectories against the unchanged rig."""
from pathlib import Path
import sys
import numpy as np
from scipy.interpolate import BSpline
from scipy.ndimage import gaussian_filter1d
from distal import distal

out=Path(__file__).resolve().parent
def design():
    # 49 controls over six seconds. Clamped ends reproduce the first and last pose.
    knots=np.r_[[0.]*4,np.linspace(0,144,47)[1:-1],[144.]*4]
    return BSpline.design_matrix(np.arange(145),knots,3).toarray()

def filter_pose(samples,translation):
    # Start with poses that were directly solved in R23. Intervening evaluations
    # there include the residual between bone and corrective interpolation.
    knots=np.arange(0,145,3)
    local=samples[::3]-translation[::3,None]
    from scipy.interpolate import CubicSpline
    trajectory=CubicSpline(knots,local,axis=0)(np.arange(145))
    smooth=gaussian_filter1d(trajectory,2.65,axis=0,mode='nearest')
    ramp=np.exp(-np.arange(145)/3.6)
    smooth+=ramp[:,None,None]*(trajectory[0]-smooth[0])
    smooth+=ramp[::-1,None,None]*(trajectory[-1]-smooth[-1])
    return (smooth+translation[:,None]).astype('float32')

if __name__=='__main__':
    scratch=Path(sys.argv[1])
    data=np.load(scratch/'r23.npz')
    face=np.load(out.parent/'trace-r22/heading-fit.npz')['translation'][:,2:]
    weights=design()
    np.save(scratch/'time-basis.npy',weights)
    goals={}
    for name in ['skin','cups']:
        smooth=filter_pose(data[name],face)
        # Preserve R22 head movement separately from the arm solve.
        z=data[name][0,:,2]
        pin=np.clip((z-4.18)/.30,0,1)
        pin=pin*pin*(3-2*pin)
        smooth+=pin[None,:,None]*(data[name]-smooth)
        goals[name]=smooth
    if '--time-only' not in sys.argv:
        distal(goals['skin'],goals['cups'],np.load(scratch/'material.npz'))
    for name,value in goals.items():
        np.save(scratch/(name+'-goal.npy'),value)
