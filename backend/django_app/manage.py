#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys
from pathlib import Path

def main():
    """Run administrative tasks."""
    # Ensure backend and backend/django_app are on python path
    current_dir = Path(__file__).resolve().parent
    backend_dir = current_dir.parent
    workspace_dir = backend_dir.parent

    for path in [str(current_dir), str(backend_dir), str(workspace_dir)]:
        if path not in sys.path:
            sys.path.insert(0, path)

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()

