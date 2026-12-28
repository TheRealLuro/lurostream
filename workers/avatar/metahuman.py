# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy>=2"]
# ///
"""Writes the owner's head and neck (me.obj) and whole shape (body.obj), with their scanned skin, as meshes MetaHuman can be made from. Centimetres, z up, turned so that Unreal shows them looking along its +Y.
metahuman.py <work> <skin.png> <out folder>"""
import os, shutil, sys
import numpy as np
NECK = 17                                                                       # how far below the chin the mesh goes on, in cm

def cut(points, faces, uv_faces, low):
    """Keeps the triangles that lie wholly above `low`, and renumbers what is left."""
    keep = (points[faces][:, :, 1] > low).all(1); f, u = faces[keep], uv_faces[keep]
    used, new = np.unique(f, return_inverse=True); return used, new.reshape(-1, 3), u

if __name__ == "__main__":
    W, skin, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True); d = np.load(W+"/av/hero.npz"); p, f = d["rest"].astype(float), d["faces"]; uv = d["faces_uv"]; print({k: d[k].shape for k in ("rest", "faces", "faces_uv", "mark")})
    chin = d["mark"][152]; used, new, u = cut(p, f, uv, chin[1]-NECK); q = p[used]; shutil.copy(skin, out+"/skin.png")
    def write(name, q, new, u):
        with open(f"{out}/{name}.obj", "w") as o:
            # Unreal turns the y of an .obj round, so forward is written as -y
            o.write(f"mtllib me.mtl\no {name}\n"); o.writelines("v %.5f %.5f %.5f\n" % (x, -z, y) for x, y, z in q); o.writelines("vt %.6f %.6f\n" % tuple(x) for x in u.reshape(-1, 2)); o.write("usemtl skin\n")
            o.writelines("f "+" ".join(f"{a+1}/{n*3+k+1}" for k, a in enumerate(t))+"\n" for n, t in enumerate(new))
    write("me", q, new, u); used, new2, u2 = cut(p, f, uv, -1e9); write("body", p[used], new2, u2)
    open(out+"/me.mtl", "w").write("newmtl skin\nKd 1 1 1\nmap_Kd skin.png\n"); print("head:", len(q), "points,", len(new), "triangles; from", q.min(0).round(1), "to", q.max(0).round(1), "chin", chin.round(1))
