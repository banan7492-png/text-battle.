@echo off
rem Збірка під Windows: подвійний клік або запуск із консолі
python -m pip install -r requirements-build.txt
python build.py
pause
