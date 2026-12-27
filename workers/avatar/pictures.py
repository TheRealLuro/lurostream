"""Filling holes in pictures and joining several into one."""
import cv2, numpy as np

def levels(x, n):
    out = [x]
    for _ in range(n): out.append(cv2.resize(out[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    return out
def fill(x, ok, n=9):
    """Fills the holes of a picture from what lies around them."""
    lev = levels(np.dstack([x*ok[..., None], ok]).astype(np.float32), n); y = lev[-1]; y = y/np.maximum(y[..., -1:], 1e-6)*np.array([1.]*(y.shape[2]-1)+[1.], np.float32)
    for q in lev[-2::-1]: y = cv2.resize(y, q.shape[1::-1], interpolation=cv2.INTER_LINEAR); a = np.clip(q[..., -1:], 0, 1); y = np.where(a > .999, q, q+(1-a)*y/np.maximum(y[..., -1:], 1e-6))
    return y[..., :-1]
def join(pics, votes, n=7):
    """Joins pictures so that broad colour melts together while fine detail changes over quickly."""
    total = None; v = np.maximum(sum(votes), 1e-6); up = lambda a, like: cv2.resize(a, like.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    for p, w in zip(pics, votes):
        P, V = levels(p.astype(np.float32), n), levels((w/v).astype(np.float32), n); L = [P[i]-up(P[i+1], P[i]) for i in range(n)]+[P[n]]; L = [l*V[i][..., None] for i, l in enumerate(L)]; total = L if total is None else [a+b for a, b in zip(total, L)]
    y = total[-1]
    for l in total[-2::-1]: y = up(y, l)+l
    return y
