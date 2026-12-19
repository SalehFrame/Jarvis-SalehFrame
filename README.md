<p align="center"><img src="logo.png" width="320" alt="SalehFrame"></p>

# Jarvis

[فارسی](README.fa.md) | English

A personal, Persian-first voice assistant for Windows 10/11. It runs a local AI (Qwen through Ollama) or any OpenAI-compatible API, understands your voice, and acts on your PC and Telegram, always after your approval.

## Install (one command)

Open PowerShell and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/SalehFrame/Jarvis-SalehFrame/main/get.ps1 | iex"
```

It downloads the latest release, verifies its checksum, installs Python, Ollama, the libraries, the offline voices and the models, builds `Jarvis.exe` and starts it. About 6 GB the first time.
You can stop the installer at any moment and run `install.bat` again: it continues where it stopped.

Manual install: download `jarvis-windows.zip` from Releases, extract it into an empty folder with an English path (for example `C:\Jarvis`) and run `install.bat`.

## Features
- Voice and text commands in Persian and English, offline speech recognition (Whisper) and offline voice (Piper)
- Live chat mode: talk back and forth hands-free
- Telegram: read a chat, send messages, files and folders
- Memory and reminders, daily briefing, clipboard, system status, screenshots, volume and power control, web search, weather
- Approval before every action (`y` or saying "confirm"); can be switched off in Settings
- Themes: SalehFrame, Jarvis, Black, White. Performance modes: Fast, Balanced, Cool (less heat)
- Built-in updater: Settings > Check for updates

## Setup
- Telegram: get `api_id` and `api_hash` from my.telegram.org and enter them in Settings.
- Online AI: in Settings choose a provider (avalai, openai, openrouter, custom) and enter the URL, model and key.
- Blocked downloads: mirrors are listed in `mirrors.json`; you can put `OllamaSetup.exe` next to `install.bat`; a proxy can be set in Settings.

## Folders Jarvis may touch
File search, opening and sending work only inside the folders listed in `allowed_folders` in `config.json` (default: drive `D:\` if it exists, otherwise your user folder). Add your own folders there.

## Troubleshooting
- **"CUDA error" from the model**: Jarvis switches to CPU mode by itself. You can also pick "CPU only" in Settings, and update your NVIDIA driver.
- **PC gets hot**: Settings > Performance > Cool and quiet.
- **Installer looks frozen**: do not click inside its window; just wait, or close it and run `install.bat` again.

- **Something does not work and you do not know why**: run `diagnose.bat` (or Settings > Diagnostics). It tests Ollama and your online provider the same way Jarvis does and writes `diagnostics.txt` (no keys inside). Send that file when you ask for help.

**Online model tip (AvalAI):** use "Load model list" in Settings. Good cheap choices that support tools are `claude-haiku-5-5`, `gemini-2.5-flash-lite` and `gpt-4.1-nano`.

- **Loud fan or slow answers**: a local AI on a PC without a strong graphics card works hard. Use Settings > Performance > Cool and quiet, a smaller model (`qwen3:1.7b`), or an online API (the best experience on weaker PCs). Jarvis unloads the models from memory when idle.

## Uninstall
Run `uninstall.bat` and tick what to remove: Jarvis files, Python libraries, voices, speech models, the AI models Jarvis uses in Ollama, Ollama itself, all Ollama data, Python 3.14. Your settings and Telegram login are kept unless you tick them.

## Privacy and safety
Never publish `config.json`, `data.json` or `jarvis.session` (they hold your keys and your Telegram login). With an online AI, your commands go to that provider. Piper is GPL-3.0 licensed and installed separately by pip.

Author: [SalehFrame](https://github.com/SalehFrame)
