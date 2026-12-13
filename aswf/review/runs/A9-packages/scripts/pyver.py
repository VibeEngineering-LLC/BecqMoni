import ast, sys, pathlib
sys.stdout.reconfigure(encoding='utf-8')
for p in sorted(pathlib.Path(sys.argv[1]).glob('*.py')):
    src = p.read_text(encoding='utf-8')
    for v in [(3,8),(3,9),(3,10)]:
        try: ast.parse(src, feature_version=v); print(p.name, v, 'ok')
        except SyntaxError as e: print(p.name, v, 'SyntaxError', e.lineno, e.msg)
    t = ast.parse(src)
    for n in ast.walk(t):
        if isinstance(n, ast.Call):
            for k in n.keywords:
                if k.arg == 'strict': print('  zip strict=', p.name, n.lineno)
        if isinstance(n, ast.Attribute) and n.attr in ('removeprefix','removesuffix','bit_count','pairwise','UTC'):
            print('  attr', n.attr, p.name, n.lineno)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) and any(isinstance(x, ast.Name) and x.id in ('int','str','bytes','float','None','list','dict') for x in (n.left,n.right)):
            print('  X|Y type?', p.name, n.lineno)
        if isinstance(n,(ast.ImportFrom)): print('  from', n.module, [a.name for a in n.names], p.name, n.lineno)
        if isinstance(n,ast.Import): print('  import', [a.name for a in n.names], p.name, n.lineno)
