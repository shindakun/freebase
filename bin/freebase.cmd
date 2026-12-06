@echo off
python -I "%~dp0..\lib\launch.py" %*
exit /b %ERRORLEVEL%
