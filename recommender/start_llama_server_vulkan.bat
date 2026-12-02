@echo off
setlocal

rem Keep this BAT file in the same directory as llama-server.exe.
set "LLAMA_SERVER=%~dp0llama-server.exe"
set "MODEL_PATH=C:\Users\TAN Develop 03\Desktop\workspace\LocalLLM\Qwen3-4B-Instruct-2507-Q4_K_M.gguf"

if not exist "%LLAMA_SERVER%" (
    echo [ERROR] llama-server.exe was not found:
    echo         "%LLAMA_SERVER%"
    echo.
    echo Put this BAT file in the llama.cpp extracted directory.
    pause
    exit /b 1
)

if not exist "%MODEL_PATH%" (
    echo [ERROR] Model file was not found:
    echo         "%MODEL_PATH%"
    pause
    exit /b 1
)

echo Starting llama.cpp server...
echo Model: %MODEL_PATH%
echo API:   http://127.0.0.1:8080/v1
echo.

pushd "%~dp0"
"%LLAMA_SERVER%" ^
    --model "%MODEL_PATH%" ^
    --host 127.0.0.1 ^
    --port 8080 ^
    --alias qwen3-4b-instruct-2507 ^
    --n-gpu-layers 99 ^
    --ctx-size 4096
set "EXIT_CODE=%ERRORLEVEL%"
popd

echo.
echo llama-server exited with code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%
