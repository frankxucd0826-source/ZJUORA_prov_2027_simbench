@echo off
setlocal
pushd "%~dp0"
if not exist "runtime\win\python.exe" (
  echo Unpack the matching Windows practice runtime here first.
  popd
  if "%~1"=="" pause
  exit /b 2
)
"runtime\win\python.exe" -I -B -X utf8 -c "import runpy;runpy.run_path('practice.py',run_name='__main__')" %*
set "rc=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %rc%
