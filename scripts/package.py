"""Build an App Service source ZIP with main.py at its root and no local secrets."""

from pathlib import Path
import argparse
import json
import re
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--revision', help='Git commit SHA to publish as release evidence')
parser.add_argument('--run-id', help='GitHub Actions workflow run ID')
args = parser.parse_args()
if args.revision and not re.fullmatch(r'[0-9a-fA-F]{40}', args.revision):
    parser.error('--revision must be a full 40-character Git commit SHA')
if args.run_id and (not args.run_id.isdecimal() or not args.revision):
    parser.error('--run-id must be numeric and supplied with --revision')

root = Path(__file__).resolve().parents[1]
files = ["main.py", "audio_pipeline.py", "language_service.py", "study_material.py",
         "speech_output.py", "telemetry.py", "summary_service.py", "source_study_guide.py",
         "errors.py", "requirements.txt", "startup.sh"]
target = root / "deployment.zip"
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    for name in files:
        archive.write(root / name, name)
    for path in sorted((root / "static").glob("*")):
        if path.is_file() and path.name != 'release.json':
            archive.write(path, path.relative_to(root))
    if args.revision:
        archive.writestr('static/release.json', json.dumps({
            'revision': args.revision.lower(), 'workflow_run_id': args.run_id,
        }) + '\n')
print(f"Created {target.name}; source only, no .env or virtual environment.")
