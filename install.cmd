@echo off
rem Nexo - installer for Windows. It takes the same options as install.sh:
rem
rem   .\install.cmd --check --vault "%USERPROFILE%\Documents\Nexo"   plan only: writes nothing
rem   .\install.cmd --vault "%USERPROFILE%\Documents\Nexo"           install or upgrade; safe to rerun
rem   .\install.cmd --help                                           every option
rem
rem In PowerShell write $HOME instead of %USERPROFILE%.
rem Requires Python 3.11 or newer. Standard: docs/install/standard.md
setlocal
set "PYTHONUTF8=1"
rem Looking for a Python must not download one: only the user decides to install software.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "NEXO_PYTHON="
for %%P in ("py -3" "python" "python3" "py -3.15" "py -3.14" "py -3.13" "py -3.12" "py -3.11") do call :try %%~P
if not defined NEXO_PYTHON goto :missing
%NEXO_PYTHON% "%~dp0scripts\install.py" %*
exit /b %errorlevel%

:try
if defined NEXO_PYTHON exit /b 0
rem With "call", because pyenv and other managers make python a batch file, which would not come back.
call %* -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
rem Compared with 0: a Python that cannot start gives a negative number, which "if errorlevel" takes for a success.
if %errorlevel% equ 0 set "NEXO_PYTHON=%*"
exit /b 0

:missing
>&2 echo error: Python 3.11 or newer is required and was not found.
>&2 echo   Run: winget install Python.Python.3.13
>&2 echo   or download it from https://www.python.org/downloads/
>&2 echo   Then open a new terminal and run .\install.cmd again.
exit /b 1
