@echo off
python -I "%~dp0..\lib\context.py" %*
exit /b %ERRORLEVEL%
