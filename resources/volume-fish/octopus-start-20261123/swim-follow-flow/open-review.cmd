@echo off
setlocal
if defined GODOT_EXE if exist "%GODOT_EXE%" goto ready
set "GODOT_EXE=E:\Godot_v4.6.1-stable_mono_win64\Godot_v4.6.1-stable_mono_win64.exe"
if exist "%GODOT_EXE%" goto ready
where godot.exe >nul 2>nul || exit /b 1
set "GODOT_EXE=godot.exe"
:ready
start "" "%GODOT_EXE%" --path "%~dp0..\arms-r26\review" --script "%~dp0..\swim-follow-23-42\Review.gd" --rendering-method gl_compatibility --resolution 790x720 -- --asset "%~dp0swim.glb"
