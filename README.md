# Masri AI Studio

Turns an Egyptian Arabic script into a narrated video. Write the text, choose a voice, choose a style, press one button. The page is in Egyptian Arabic. It runs on your own computer, and your scripts and recordings stay there.

**برنامج مجاني بيحوّل النص المصري لفيديو بصوت مصري، وكل حاجة بتتعمل على جهازك.**

![Whiteboard](masri/assets/previews/whiteboard.jpg) ![Stickman](masri/assets/previews/stickman.jpg) ![Moving pictures](masri/assets/previews/pictures.jpg)

> **Non-commercial use only.** The voice model is built on weights licensed CC BY-NC. Don't earn money from the videos. See [NOTICE.md](NOTICE.md).

## What you need

- **Mac:** an Apple chip (M1 or newer) and macOS 14 or newer.
- **Windows:** Windows 10 or 11, 64-bit, with an Intel or AMD processor.
- 8 GB of memory and 8 GB of free disk space. The install downloads about 3.5 GB.

Intel Macs are not supported.

## Install on Windows

Download [Masri-AI-Studio-Setup.exe](https://github.com/sherifalnimr/masri-ai-studio/releases/latest/download/Masri-AI-Studio-Setup.exe) and open it. Windows may say it protected your PC, because the app is not registered with Microsoft. Press **More info**, then **Run anyway**. A black window shows the download; leave it open until it closes by itself. Then open **Masri AI Studio** from the desktop.

To update, run the newer setup. If the installation fails, run it again and it continues. The details are in `%LOCALAPPDATA%\Programs\MasriAIStudio\install-log.txt`.

## Install on a Mac

**With the DMG:** download [Masri-AI-Studio.dmg](https://github.com/sherifalnimr/masri-ai-studio/releases/latest/download/Masri-AI-Studio.dmg), open it, and double-click `Install Masri AI Studio.command`. macOS will block it, because the app is not registered with Apple. Open System Settings, then Privacy & Security, scroll down and press **Open Anyway**.

**With Terminal, without that warning:** paste this line and press Return:

    curl -fsSL https://raw.githubusercontent.com/sherifalnimr/masri-ai-studio/main/install.sh | bash

Then open **Masri AI Studio** from Spotlight, or from the Applications folder inside your home folder. To update, install again.

## Good to know

- **Speed:** on an 8 GB M2, one sentence takes 25 to 60 seconds to record at the أدق setting. سريع does half the work. On Windows the voice runs on the processor, not the graphics card: a 4-core test machine took about 30 seconds for a very short sentence at سريع. Long scripts take a while, and you can close the page while they run.
- **Voices:** 19 ready voices, 12 men and 7 women.
- **Your own voice:** record the consent sentence on screen, and use only your own voice or that of someone who agreed. The recording stays on your computer and can be deleted.
- **AI pictures (optional, Mac only):** a button inside the app downloads a picture maker, about 4 GB.
- **Internet:** used for installing, for searching free photos on Wikimedia Commons, and for the optional picture maker. Nothing else.
- **Say it's a computer voice** when you publish a video, so nobody is misled.

## Where things are

| | Mac | Windows |
|---|---|---|
| Videos, with subtitles and narration | `Movies/MasriAIStudio` | `Videos\MasriAIStudio` |
| Projects, voices, backups and logs | `~/Library/Application Support/MasriAIStudio` | `%LOCALAPPDATA%\MasriAIStudio` |

## Remove

**Windows:** Settings, Apps, Masri AI Studio, Uninstall. Your projects and voices stay in the folder above until you delete it.

**Mac:** delete `Masri AI Studio` from the Applications folder in your home folder, and `~/Library/Application Support/MasriAIStudio`. That folder also holds your projects and voices, so keep a copy if you want them. On both, the downloaded voice model is in `.cache/huggingface/hub` in your home folder, in the folders `models--mohammedaly22--VoiceTut-TTS` and `models--k2-fsa--OmniVoice`.

## For developers

    python3.11 -m venv env && env/bin/pip install -r requirements-dev.txt
    env/bin/python -m pytest
    env/bin/python app.py

`requirements-mac.lock` and `requirements-windows.lock` hold the exact versions the installers use.
