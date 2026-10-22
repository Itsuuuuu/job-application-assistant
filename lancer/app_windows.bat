@echo off
rem Double-clic : installe ce qu'il faut (la premiere fois), puis ouvre l'assistant de candidature (Windows).
rem Pour l'arreter : ferme cette fenetre.
chcp 65001 >nul
cd /d "%~dp0.."
set ADRESSE=http://127.0.0.1:8000

set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>nul || goto python

code\.venv\Scripts\python -c "import flask, reportlab, pypdf, yaml, pydantic, requests, jinja2, keyring, cryptography, sqlcipher3" >nul 2>nul
if errorlevel 1 (
  echo Installation ^(une seule fois, environ une minute^)...
  if exist code\.venv rmdir /s /q code\.venv
  %PY% -m venv code\.venv || goto erreur
  code\.venv\Scripts\python -m pip install -q -r code\requirements.txt || goto erreur
)

echo Assistant de candidature : %ADRESSE%
echo Ferme cette fenetre pour l'arreter.
cd code
.venv\Scripts\python -m app
goto :eof

:python
echo Il faut Python 3.10 ou plus recent. La page de telechargement va s'ouvrir :
echo installe-le en cochant "Add python.exe to PATH", puis relance.
start https://www.python.org/downloads/
pause
goto :eof

:erreur
echo Installation impossible : verifie ta connexion internet, puis relance.
pause
