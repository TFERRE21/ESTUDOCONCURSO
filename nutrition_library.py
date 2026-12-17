"""Bundled, versioned SES-DF cargo 20 study pack. No AI or external calls."""
import base64
import io
import json
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent / "data"

@lru_cache(maxsize=1)
def catalog():
    rows = json.loads((ROOT / "nutricionista_2026.json").read_text(encoding="utf-8"))
    plan = json.loads((ROOT / "ses_df_2026.json").read_text(encoding="utf-8"))
    expected = [(subject, title) for key in ("0", "20") for subject, titles in plan[key][1] for title in titles]
    if len(rows) != 48 or len(rows) != len(expected):
        raise ValueError("Coleção de Nutrição incompatível com o edital.")
    for n, (row, pair) in enumerate(zip(rows, expected), 1):
        if row["stage"] != n or (row["subject"], row["scope"]) != pair:
            raise ValueError("Etapa de Nutrição divergente da planilha.")
    return {r["stage"]: r for r in rows}

@lru_cache(maxsize=1)
def archive_bytes():
    # The split transport is committed as text; no extraction or AI API is needed on the VPS.
    parts = [(ROOT / f"nutricionista_pdfs_{n}.b64").read_text(encoding="ascii").strip() for n in range(1, 5)]
    return base64.b64decode("".join(parts), validate=True)

def pdf_for(stage):
    if type(stage) is not int or stage not in catalog():
        raise KeyError(stage)
    with ZipFile(io.BytesIO(archive_bytes())) as z:
        raw = z.read(f"etapa-{stage:02d}.pdf")
    if not raw.startswith(b"%PDF") or len(raw) > 9 * 1024 * 1024:
        raise ValueError("Apostila do pacote inválida.")
    return raw
