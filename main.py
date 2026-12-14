"""Entry point. Examples:

python main.py run "Data Analyst, Bangalore"
python main.py api
python main.py ui
"""

from app.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
