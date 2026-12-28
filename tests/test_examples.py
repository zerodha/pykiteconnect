import ast
import glob
import os

import pytest

EXAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "examples")
CONNECT_MODULE = os.path.join(os.path.dirname(__file__), "..", "kiteconnect", "connect.py")

EXAMPLES = sorted(glob.glob(os.path.join(EXAMPLES_DIR, "*.py")))


def _accepted_parameters(method_name):
    with open(CONNECT_MODULE) as f:
        tree = ast.parse(f.read(), filename=CONNECT_MODULE)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == method_name:
            return {arg.arg for arg in node.args.args}
    raise AssertionError(f"{method_name} not found in kiteconnect/connect.py")


def _calls_to(path, method_name):
    with open(path) as f:
        tree = ast.parse(f.read(), filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == method_name:
                yield node


@pytest.mark.parametrize("path", EXAMPLES, ids=[os.path.basename(p) for p in EXAMPLES])
def test_examples_call_generate_session_with_valid_arguments(path):
    parameters = _accepted_parameters("generate_session")

    for call in _calls_to(path, "generate_session"):
        kwargs = {kw.arg for kw in call.keywords if kw.arg}
        unexpected = kwargs - parameters
        assert not unexpected, (
            f"{os.path.basename(path)} calls generate_session with unexpected keyword "
            f"argument(s) {sorted(unexpected)}; it accepts {sorted(parameters)}"
        )
        positional = len([arg for arg in call.args if not isinstance(arg, ast.Starred)])
        assert positional + len(kwargs) <= len(parameters), (
            f"{os.path.basename(path)} passes too many arguments to generate_session"
        )
