"""Run: uv run --no-project --with pytest --with numpy --with torch pytest games/tests/test_give_way.py"""
import ast
import socket
from pathlib import Path


def test_training_stands_still_while_a_stream_answers():
    # Only this one function, so that the test does not need the whole trainer.
    tree = ast.parse((Path(__file__).resolve().parents[1] / "train.py").read_text(encoding="utf-8"))
    space = {"socket": socket}
    exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "taken"], []), "train.py", "exec"), space)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); s.listen()
        port = s.getsockname()[1]
        assert space["taken"](port)
    assert not space["taken"](port)
