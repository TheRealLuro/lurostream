# /// script
# requires-python = "==3.12.*"
# dependencies = ["onnx", "onnxconverter-common", "numpy>=2"]
# ///
"""Makes a half-size copy of Ditto's hearing model. half.py <models>"""
import pathlib, sys
import onnx
from onnxconverter_common import float16
f = next(p for p in pathlib.Path(sys.argv[1]).rglob("*hubert*.onnx") if not p.stem.endswith("_half")); out = f.with_name(f.stem+"_half.onnx")
onnx.save(float16.convert_float_to_float16(onnx.load(f), keep_io_types=True, disable_shape_infer=True), out); print(out.name, round(f.stat().st_size/1e6), "->", round(out.stat().st_size/1e6), "MB")
