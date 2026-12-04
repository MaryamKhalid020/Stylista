@echo off
cd /d "%~dp0backend"
.venv312\Scripts\python.exe -m pip install -q httpx
echo === API tests (wardrobe, privacy, suggestions, feedback) ===
.venv312\Scripts\python.exe -m unittest discover -s tests -v
echo.
echo === ML tests (first run downloads the CLIP model, ~600 MB) ===
cd /d "%~dp0"
backend\.venv312\Scripts\python.exe -m unittest discover -s backend/ml/tests -p "test_*.py"
echo.
echo === App tests ===
cd /d "%~dp0frontend"
node --test src/lib/__tests__/outfit-compatibility.test.mjs
pause
