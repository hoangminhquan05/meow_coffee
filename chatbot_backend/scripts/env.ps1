# Load chatbot backend environment into the CURRENT PowerShell session.
# Usage (note the leading dot):  . chatbot_backend\scripts\env.ps1
# The service account key must live OUTSIDE the repo (never commit it).
Remove-Item Env:FIRESTORE_EMULATOR_HOST -ErrorAction SilentlyContinue
Remove-Item Env:FIREBASE_AUTH_EMULATOR_HOST -ErrorAction SilentlyContinue
$env:FIREBASE_PROJECT_ID = 'meowcoffee-cb07b'
$env:GOOGLE_APPLICATION_CREDENTIALS = 'D:\mq\DACN2\secrets\meowcoffee-chatbot-sa.json'
# JSON line {url, token, model} printed by the Kaggle notebook (also outside the repo).
$env:KAGGLE_LLM_FILE = 'D:\mq\DACN2\secrets\kaggle_llm.json'
Write-Host 'Env loaded: project meowcoffee-cb07b, key + Kaggle file in D:\mq\DACN2\secrets'
