"""Check application syntax and templates without touching production data."""
from pathlib import Path
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parent
MODULES = ("app.py", "catalog.py", "engine.py", "storage.py", "learning.py", "study_center.py", "test_catalog.py", "national_motor.py", "national_sources.py", "national_content.py")

def main():
    for name in MODULES:
        path = ROOT / name
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        print("Python OK:", name)
    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")))
    # Flask-WTF supplies csrf_token at render time; parsing does not need it.
    for path in sorted((ROOT / "templates").rglob("*.html")):
        name = path.relative_to(ROOT / "templates").as_posix()
        env.get_template(name)
        print("Jinja OK:", name)

if __name__ == "__main__":
    main()
