FROM python:3.11-alpine
CMD ["python", "-c", "import sys; sys.stderr.write('flask-counter v2 intentionally broken\\n'); sys.exit(1)"]
