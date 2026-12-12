"""Bundle the reviewed modules. No downloads or external dependencies."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'App'
sources=root/'Source'
parts=[]
for name in ('logic.mjs','index.mjs'):
    text=(sources/name).read_text(encoding='utf-8')
    lines=[line for line in text.splitlines() if not line.startswith('import ') or "from './" not in line]
    parts.append('\n'.join(lines))
(root/'dist').mkdir(exist_ok=True)
(root/'dist'/'index.mjs').write_text('\n\n'.join(parts)+'\n',encoding='utf-8',newline='\n')
print('Built single ESM entry')

# Generated in-app backend copies. Do not edit generated copies.
backend=root/'backend';backend.mkdir(exist_ok=True)
(backend/'__init__.py').write_text('',encoding='utf-8',newline='\n')
for path in (root/'Backend_Source').glob('*.py'):
    (backend/path.name).write_text(path.read_text(encoding='utf-8'),encoding='utf-8',newline='\n')
for name in ('memory_catalog.py','core_bot.py','transports.py','vault_memory.py','rule_audit.py','vault_sync.py','local_trial.py','basalt_connection.py'):
    text=(root.parent/'Runtime'/name).read_text(encoding='utf-8')
    for module in ('core_bot','transports','vault_memory','rule_audit','local_trial'):
        text=text.replace(f'from {module} import',f'from .{module} import')
    (backend/name).write_text(text,encoding='utf-8',newline='\n')
