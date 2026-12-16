@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
rem Check the interpreter before running anything that creates a workspace.
set "subtitle_python=py -3"
%subtitle_python% -S -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto launch
set "subtitle_python=python"
%subtitle_python% -S -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto launch
echo Install Python 3.10 or later from https://www.python.org/downloads/ 1>&2
echo Enable the Python launcher or add Python to PATH, then try again. 1>&2
set "subtitle_exit=1"
goto finish

:launch
if /i "%~1"=="--video-demo" goto video_demo
if /i "%~1"=="--demo" goto demo
%subtitle_python% -S -m subtitle_translator.tool gui %*
set "subtitle_exit=%ERRORLEVEL%"
goto finish

:video_demo
if not "%~2"=="" (
    echo Use --video-demo alone. This creates a separate synthetic video project. 1>&2
    set "subtitle_exit=2"
    goto finish
)
%subtitle_python% -X utf8 -S examples\video_demo.py
set "subtitle_exit=%ERRORLEVEL%"
goto finish

:demo
if not "%~2"=="" (
    echo Use --demo alone. The practice project has its own workspace. 1>&2
    set "subtitle_exit=2"
    goto finish
)
%subtitle_python% -X utf8 -S examples\cloud-mail\demo.py
set "subtitle_exit=%ERRORLEVEL%"

:finish
popd
rem Keep errors visible on double-click without blocking scripted calls with flags.
if not "%subtitle_exit%"=="0" if "%~1"=="" pause
exit /b %subtitle_exit%
