"""Create a private local configuration once; never overwrite existing credentials."""
from pathlib import Path
import os
import secrets

root = Path(__file__).resolve().parents[1]
path = root / '.env'
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    print('Existing .env preserved. Verify its NEO4J_PASSWORD is set and matches the existing volume.')
else:
    with os.fdopen(fd, 'w') as out:
        out.write('NEO4J_URI=bolt://127.0.0.1:7687\nNEO4J_USER=neo4j\nNEO4J_PASSWORD=Graph_Aa1_' + secrets.token_hex(16) + '\nNEO4J_DATABASE=neo4j\n')
    print('Created .env with a generated password (not printed). Keep it private.')
