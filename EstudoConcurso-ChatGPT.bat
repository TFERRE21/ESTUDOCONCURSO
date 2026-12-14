@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-chatgpt\Scripts\python.exe" (
  py -3 -m venv .venv-chatgpt
  if errorlevel 1 goto failed
)
".venv-chatgpt\Scripts\python.exe" -m pip install -r requirements-chatgpt-local.txt
if errorlevel 1 goto failed
:menu
echo.
echo EstudoConcurso - modo pessoal ChatGPT
echo 1. Conectar conta ChatGPT
echo 2. Abrir plataforma pessoal
echo 3. Listar conexoes salvas
echo 4. Desconectar conta ativa
echo 5. Sair
choice /c 12345 /n /m "Escolha: "
if errorlevel 5 exit /b 0
if errorlevel 4 goto disconnect
if errorlevel 3 goto accounts
if errorlevel 2 goto serve
if errorlevel 1 goto connect
:connect
".venv-chatgpt\Scripts\python.exe" run_chatgpt_local.py connect
goto menu
:serve
".venv-chatgpt\Scripts\python.exe" run_chatgpt_local.py serve
goto menu
:accounts
".venv-chatgpt\Scripts\python.exe" run_chatgpt_local.py accounts
goto menu
:disconnect
".venv-chatgpt\Scripts\python.exe" run_chatgpt_local.py disconnect
goto menu
:failed
echo Nao foi possivel instalar. Confira Python e a conexao.
pause
exit /b 1
