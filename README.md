# TRIKLZ27 Desktop

Windows desktop app: API profiles, API test, OpenAI-compatible chat, text-file workspace/editor.

## Build
GitHub Actions builds `TRIKLZ27.exe` automatically on every push to `main`.
Open the repository's **Actions** tab, choose the latest successful **Build TRIKLZ27 for Windows** run, then download the `TRIKLZ27-Windows` artifact.

## First launch
1. Download and extract the artifact ZIP.
2. Run `TRIKLZ27.exe`.
3. Add an API profile with Base URL, model, and API key.

Defaults: `https://triklz27.ru/v1` and `claude-opus-5`. These are user-provided defaults, not confirmation that the provider currently supports these endpoints/model.

## Security
API keys are stored in the Windows credential store when available. If that fails, the app falls back to a local config file under `%USERPROFILE%\\TRIKLZ27`, which may store the key in plaintext. Never commit your API key or the local config folder.

## Current limitations
The chat currently sends each prompt as an independent request (no conversation history). The editor handles text files only. Usage counts are basic and are not provider billing or a real monetary balance.
