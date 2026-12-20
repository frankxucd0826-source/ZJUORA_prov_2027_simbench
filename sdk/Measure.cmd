@echo off
setlocal
pushd "%~dp0"
if not exist "runtime\win\python.exe" (
  echo Unpack the matching runtime in this folder first.
  popd
  exit /b 2
)
"runtime\win\python.exe" -I -B -X utf8 -c "import runpy;runpy.run_path('core/Benchmark/public/measure_policy.py',run_name='__main__')" %*
set "rc=%errorlevel%"
popd
exit /b %rc%
