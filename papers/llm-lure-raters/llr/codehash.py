"""Digest of a Python module's code, blind to its docstrings and to its free-text note."""
from __future__ import annotations
import ast
import hashlib
NOTE_NAME = 'NOTE'

def _strip(tree: ast.Module) -> ast.Module:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    for statement in tree.body:
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target] if isinstance(statement, ast.AnnAssign) else []
        if any((isinstance(t, ast.Name) and t.id == NOTE_NAME for t in targets)):
            statement.value = ast.Constant(value='')
    return tree

def code_digest(source: str) -> str:
    tree = _strip(ast.parse(source))
    return hashlib.sha256(ast.dump(tree, include_attributes=False).encode('utf-8')).hexdigest()
