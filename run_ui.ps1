$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$uiPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $uiPython)) {
    throw 'Create the environment first: py -3.11 -m venv .venv; then install requirements-ui.txt.'
}
& $uiPython -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
