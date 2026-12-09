import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta

def database_path(instance_path):
    # The standalone VPS does not necessarily mount DATA_DIR. Use the
    # original SQLite location; an external database is selected in app.py
    # via DATABASE_URL or DB_HOST, never through this legacy variable.
    old=Path(instance_path)/"estudo.sqlite3"
    configured=os.getenv("DATA_DIR")
    if configured:
        root=Path(configured)
        if not root.is_absolute():raise RuntimeError("DATA_DIR precisa ser um caminho absoluto.")
        target=root/"estudo.sqlite3"
        if target.is_file():
            old=target
        elif old.is_file():
            import warnings
            warnings.warn("DATA_DIR sem banco restaurado: usando banco anterior existente; persistência ainda não confirmada.",RuntimeWarning)
        else:
            raise RuntimeError("Nenhum banco anterior encontrado. Restaure o banco em DATA_DIR ou configure DATABASE_URL; não será criado um banco vazio.")
    try:
        old.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    except OSError as exc:
        raise RuntimeError("Diretório SQLite indisponível: verifique as permissões ou configure DATABASE_URL.") from exc
    if not old.parent.is_dir() or not os.access(old.parent,os.W_OK|os.X_OK):
        raise RuntimeError("Diretório SQLite sem permissão de escrita: configure DATABASE_URL.")
    return old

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
