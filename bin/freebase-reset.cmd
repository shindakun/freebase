@echo off
python -I "%~dp0..\lib\reset.py" %*
exit /b %ERRORLEVEL%
