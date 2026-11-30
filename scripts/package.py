"""Build an App Service source ZIP with main.py at its root and no local secrets."""

from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
files = ["main.py", "audio_pipeline.py", "language_service.py", "study_material.py",
         "speech_output.py", "telemetry.py", "errors.py", "requirements.txt", "startup.sh"]
target = root / "deployment.zip"
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    for name in files:
        archive.write(root / name, name)
    for path in sorted((root / "static").glob("*")):
        if path.is_file():
            archive.write(path, path.relative_to(root))
print(f"Created {target.name}; source only, no .env or virtual environment.")
