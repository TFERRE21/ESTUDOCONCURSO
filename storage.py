import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta

def database_path(instance_path):
    # Preserve the previous database location unless persistent storage is explicitly configured.
    old=Path(instance_path)/"estudo.sqlite3"
    root=os.getenv("DATA_DIR")
    if not root:
        if os.getenv("REQUIRE_PERSISTENT_STORAGE")=="1":
            raise RuntimeError("Armazenamento persistente obrigatório: configure DATA_DIR no volume existente ou DATABASE_URL. Não será criado um banco temporário.")
        # Flask does not create its instance directory when SQLAlchemy is
        # configured with an absolute SQLite path. Fresh VPS releases can
        # therefore fail before the web server starts.
        try:
            old.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        except OSError as exc:
            raise RuntimeError("Diretório SQLite indisponível: configure DATA_DIR em volume persistente gravável ou DATABASE_URL") from exc
        if not old.parent.is_dir() or not os.access(old.parent,os.W_OK|os.X_OK):
            raise RuntimeError("Diretório SQLite sem permissão de escrita: configure DATA_DIR em volume persistente gravável ou DATABASE_URL")
        return old
    root=Path(root)
    if not root.is_absolute() or not root.is_dir():
        raise RuntimeError("DATA_DIR deve apontar para um diretório persistente existente")
    if not os.access(root,os.W_OK|os.X_OK):
        raise RuntimeError("Volume DATA_DIR sem permissão de gravação para a aplicação.")
    target=root/"estudo.sqlite3"
    if not target.exists() and old.exists():
        raise RuntimeError("Banco anterior encontrado. Execute a migração documentada antes de iniciar.")
    if not target.exists() and os.getenv("ALLOW_NEW_DATABASE")!="1":
        raise RuntimeError("Banco persistente ausente. Restaure o backup ou autorize explicitamente a criação inicial.")
    return target

def backup_sqlite(source, destination):
    source=Path(source)
    destination=Path(destination)
    if not source.is_file() or destination.exists():
        raise RuntimeError("Origem ausente ou destino já existente")
    destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True) as src, sqlite3.connect(destination) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise RuntimeError("Backup inválido")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("destination")
    args=parser.parse_args()
    print(backup_sqlite(args.source,args.destination))
