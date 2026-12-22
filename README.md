# WisperAnk — local voice dictation for macOS

Hold a hotkey, speak, release: your words are typed into whatever app you're using.
Speech recognition runs **entirely on your Mac** with [Whisper](https://github.com/openai/whisper)
(via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)). No account, no API key, and
no audio ever leaves your computer.

![Platform](https://img.shields.io/badge/platform-macOS-blue)
![Python](https://img.shields.io/badge/python-3.10--3.14-green)
![License](https://img.shields.io/badge/license-MIT-orange)

- ⌨️ **Works in any app:** editors, browsers, Slack, terminals, anything with a text cursor
- 🎯 **Push-to-talk or toggle:** hold `Option+D` to talk, or press once to start and again to stop
- 🎙️ **Menu bar app** with a native Settings window. Changes apply without a restart.
- 🌍 **99 languages**, mixed-language speech, and translation into English
- 📖 **Personal dictionary** for names and jargon Whisper keeps getting wrong
- ✨ Optional grammar correction and offline translation into other languages

---

## Contents

1. [Quick start](#quick-start)
2. [Requirements](#requirements)
3. [Installation, step by step](#installation-step-by-step)
4. [Grant permissions](#grant-permissions)
5. [Using it](#using-it)
6. [Settings](#settings)
7. [Optional extras](#optional-extras)
8. [Troubleshooting](#troubleshooting)
9. [Updating and uninstalling](#updating-and-uninstalling)
10. [Privacy](#privacy)
11. [Development](#development)

---

## Quick start

If you already have [Homebrew](https://brew.sh):

```bash
brew install python@3.13 git
git clone https://github.com/a2ankitrai/whisper-ank.git
cd whisper-ank
./install.sh
./start_dictation.sh
```

Then allow the permission prompts ([details](#grant-permissions)), click into any text field,
**hold `Option+D`, speak, and release.**

---

## Requirements

| | |
|---|---|
| **Mac** | Apple Silicon (M1 or newer) recommended. Intel Macs work but transcribe more slowly. |
| **macOS** | 13 Ventura or newer (developed and tested on macOS 26, Apple Silicon) |
| **Python** | 3.10 – 3.14 from **Homebrew** or **python.org** (3.10 – 3.13 on Intel Macs) |
| **Disk** | ~300 MB for the app and its libraries, plus 150 MB – 3 GB for the speech model |
| **Memory** | 4 GB minimum; 8 GB or more for the `medium` / `large-v3` models |
| **Internet** | Only during installation and the first time a model is used |

> **Why not the Python that comes with macOS?** Apple's built-in `python3` is version 3.9,
> and the macOS libraries this app depends on fail to install on it. `install.sh` picks a
> compatible Python automatically and tells you what to install if it can't find one.

---

## Installation, step by step

### 1. Install Homebrew and Python

Skip whatever you already have.

```bash
# Homebrew (https://brew.sh)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Python and git
brew install python@3.13 git
```

Prefer not to use Homebrew? Install Python 3.13 from
[python.org](https://www.python.org/downloads/macos/) instead. That works too.

### 2. Download WisperAnk

```bash
git clone https://github.com/a2ankitrai/whisper-ank.git
cd whisper-ank
```

The folder can live anywhere, but **keep it in the same place** after installing: the app
runs its code from that folder. If you move it, run `./build_app.sh` again.

### 3. Run the installer

```bash
./install.sh
```

The installer:

1. checks that you're on macOS and finds a compatible Python
2. creates a private environment in `venv/` (nothing is installed system-wide)
3. installs the dependencies
4. downloads the default speech model (`base`, ~150 MB)
5. builds `WisperAnk.app` so the app has a proper name and icon in the Dock

It is safe to run again at any time, for example after updating.

<details>
<summary>Prefer to do it by hand?</summary>

```bash
python3.13 -m venv venv
./venv/bin/pip install -r requirements.txt
./build_app.sh          # optional: Dock name and icon
./venv/bin/python dictation.py
```
</details>

### 4. Start it

```bash
./start_dictation.sh
```

A 🎙️ appears in the menu bar and WisperAnk shows up in the Dock. Starting it the first time
can take a few seconds while the model loads. The terminal window can be closed afterwards.

To start WisperAnk from Launchpad or Spotlight like any other app instead, run
`./build_app.sh --install` once. That copies it into `/Applications`.

---

## Grant permissions

macOS will ask for three permissions. All three are needed:

| Permission | Why it's needed | If it's missing |
|---|---|---|
| **Microphone** | to hear you | recordings are silent ("No speech detected") |
| **Input Monitoring** | to notice the `Option+D` hotkey | pressing the hotkey does nothing |
| **Accessibility** | to type the text into other apps | transcription works but no text appears |

**Who gets the permission?** macOS grants it to the app that *launched* WisperAnk:

- started with `./start_dictation.sh` → your **terminal app** (Terminal, iTerm2, VS Code, …)
- opened from Finder, Launchpad or the Dock → **WisperAnk**

If a prompt didn't appear or you clicked "Don't Allow":

1. Open **System Settings → Privacy & Security**.
2. Open **Microphone**, **Input Monitoring** and **Accessibility** in turn.
3. Switch on the right app. If it isn't listed, click **+** and add it
   (Terminal is in `/Applications/Utilities`).
4. Quit WisperAnk (menu bar 🎙️ → Quit) and start it again. Permissions only take effect
   on restart.

> Already switched on but still not working? Select the entry, remove it with **–**,
> add it again, and restart WisperAnk. This happens after the app is rebuilt or Homebrew
> upgrades Python, because macOS then treats it as a new app.

---

## Using it

1. Click where you want the text to go.
2. **Hold `Option+D`**. You hear a *tink* and the menu bar icon turns 🔴.
3. Speak.
4. **Release.** You hear a *pop*. The text is typed a moment later.

| Action | Default shortcut |
|---|---|
| Record (push-to-talk) | hold `Option+D` |
| Retype the last transcription | `Cmd+Shift+V` |
| Open Settings | menu bar 🎙️ → **Settings…**, or click the Dock icon |
| Quit | menu bar 🎙️ → **Quit**, Dock icon → **Quit**, or `./stop_dictation.sh` |

**Toggle mode.** If holding keys during long sentences is tiring, choose menu bar 🎙️ →
*Recording Mode*: press `Option+D` once to start and again to stop.

**Tips for good results**

- Pause briefly after pressing the hotkey, and release it just after you finish speaking.
- Whisper adds punctuation and capitalisation from your phrasing. Speak in full sentences.
- For names and jargon, add them to your [dictionary](#personal-dictionary).

---

## Settings

Open **menu bar 🎙️ → Settings…**, change what you need, and press **Save**. Settings are stored
in `~/.whisper_dictation/config.json` and apply immediately. Choosing a larger model
downloads it on Save, which can take a while.

| Setting | What it does |
|---|---|
| **Model size** | Speed vs. accuracy (see the table below). Default: `base` |
| **Language** | The language you speak, or *Auto-detect*. Default: English |
| **Multilingual** | For speech that mixes languages in one sentence (e.g. English + Hindi) |
| **Translate to English** | Speak any language, get English text |
| **Target language** | Translate English output into another language ([needs an extra](#optional-extras)) |
| **Grammar engine** | Optional grammar correction ([needs an extra](#optional-extras)) |
| **Remove fillers** | Strips "um", "uh" and similar filler words. See the [note below](#words-like-like-or-right-disappear) |
| **Hotwords** | Comma-separated names and terms to help recognition |
| **Dictionary** | Opens your [personal dictionary](#personal-dictionary) |
| **Audio feedback** | Start/stop sounds |
| **Record hotkey** | e.g. `alt+d`, `ctrl+shift`, `cmd+alt+r`. Modifiers: `cmd`, `shift`, `ctrl`, `alt` (Option) |
| **Recording mode** | `push_to_talk` (hold) or `toggle` (press to start, press to stop) |
| **Replay hotkey** | Retypes the last transcription. Default `cmd+shift+v` |

### Choosing a model

| Model | Download | Speed | Accuracy | Good for |
|---|---|---|---|---|
| `tiny` | 75 MB | fastest | ★★☆☆☆ | older Macs, quick notes |
| `base` | 150 MB | fast | ★★★☆☆ | **default**, everyday use |
| `small` | 480 MB | medium | ★★★★☆ | noticeably better accuracy |
| `medium` | 1.5 GB | slow | ★★★★☆ | accents, mixed languages |
| `large-v3` | 3 GB | slowest | ★★★★★ | best accuracy on fast Macs |

On Apple Silicon, `small` is a good balance.

### Personal dictionary

Fix words Whisper keeps mishearing. Open it from **Settings → Open dictionary file…**, or edit
`~/.whisper_dictation/dictionary.txt` in any editor. Write one `heard=correct` entry per line:

```
# heard=correct
kubernetis=Kubernetes
get hub=GitHub
```

Matching ignores case and only replaces whole words. The correct spellings are also passed to
Whisper as hints. After editing, press **Save** in Settings to reload the file.

### Snippets

Say a trigger phrase (or "insert" plus the trigger) to type a block of text. Add them to the
`"snippets"` section of `~/.whisper_dictation/config.json`, then restart:

```json
"snippets": {
  "signature": "Best regards,\nJane Doe",
  "address": "1 Main Street, Springfield"
}
```

### Command-line options

Everything in Settings can also be set when starting from a terminal, e.g.
`./start_dictation.sh --model small --recording-mode toggle`.
Run `./venv/bin/python dictation.py --help` for the full list.

> **Heads-up:** passing any option except `--no-gui` makes that run **ignore your saved
> Settings completely**. Every other setting falls back to its default, and nothing is saved.
> Use the Settings window for permanent changes.

Other useful flags: `--no-gui` runs in the terminal without a menu bar icon;
`--snippets-file FILE` loads snippets from a `trigger=text` file;
`--dictionary-file FILE` uses a different dictionary.

---

## Optional extras

Each of these needs one extra install step. Do it, then select the feature in Settings.

**Grammar correction: LanguageTool** (rule-based, fast). Needs Java; it downloads about
250 MB the first time it's used.

```bash
brew install openjdk
```

**Grammar correction: Gramformer** (AI-based, slower, ~1 GB including PyTorch):

```bash
./venv/bin/pip install -U git+https://github.com/PrithivirajDamodaran/Gramformer.git
```

**Translation from English into another language** (Argos Translate, offline). Each
language pack (~100 MB) downloads the first time it's used.

```bash
./venv/bin/pip install argostranslate
```

---

## Troubleshooting

**First step for almost everything:** look at the log.

```bash
tail -f dictation.log
```

#### Pressing the hotkey does nothing
- **Input Monitoring** permission is missing or stale. The log shows
  *"No keyboard events received"*. Fix it as described under [Grant permissions](#grant-permissions)
  (remove the entry, add it again, restart).
- **Secure Input is on.** While a password field is focused, or an app such as a password
  manager or iTerm2's *Secure Keyboard Entry* holds Secure Input, macOS blocks all hotkey apps.
  Leave the password field or quit that app. If it stays stuck, lock and unlock the screen.
- `Option+D` typed `∂`: the hotkey wasn't recognised. See the two points above.

#### Recording works, but no text appears
- **Accessibility** permission is missing. The log says so. Grant it and restart.
- Make sure a text field had focus when you released the hotkey.

#### "No speech detected" or the text is empty
- **Microphone** permission is missing, or the wrong input device is selected. Check
  **System Settings → Sound → Input**. The macOS microphone indicator stays on while
  WisperAnk runs; that's expected.

#### Words like "like" or "right" disappear
*Remove fillers* currently also strips words that are sometimes meaningful ("like", "right",
"well", "actually", "basically", "literally", "kind of", "sort of", "I mean", "you know",
"you see").
If that bothers you, turn off **Remove fillers** in Settings.

#### `Cmd+Shift+V` types my last dictation
That's the replay hotkey. Many apps use the same shortcut for "paste without formatting".
Pick a different **Replay hotkey** in Settings (e.g. `ctrl+alt+v`).

#### It stopped working after `brew upgrade`
Run `./stop_dictation.sh` and `./start_dictation.sh`. The start script notices the change and
rebuilds the app. Then re-grant the permissions (remove and re-add the entries).

#### `install.sh` says no compatible Python was found
Run `brew install python@3.13`, then `./install.sh` again. Python from pyenv, conda or uv
also works, but then the Dock app can't be built; run it with
`./venv/bin/python dictation.py` instead.

#### Installation fails while building `pyobjc-core`
The environment was created with Apple's Python 3.9. Delete it with `rm -rf venv` and run
`./install.sh`.

#### Transcription is slow
Choose a smaller model in Settings. Make sure the terminal isn't running under Rosetta:
`uname -m` should print `arm64` on Apple Silicon.

#### Model download fails
Check your internet connection and free disk space, then clear the partial download and
restart:
```bash
rm -rf ~/.cache/huggingface/hub/models--Systran--faster-whisper-*
```

#### The app is frozen
Get a stack dump of every thread into the log, then restart:
```bash
kill -USR1 $(cat dictation.pid)
./stop_dictation.sh && ./start_dictation.sh
```

Still stuck? [Open an issue](https://github.com/a2ankitrai/whisper-ank/issues) and include
the last 50 lines of `dictation.log`.

---

## Updating and uninstalling

**Update**

```bash
./stop_dictation.sh
git pull
./install.sh
./start_dictation.sh
```

**Uninstall**

```bash
./stop_dictation.sh
rm -rf /Applications/WisperAnk.app                          # if you used --install
rm -rf ~/.whisper_dictation                                 # settings and dictionary
rm -rf ~/.cache/huggingface/hub/models--Systran--faster-whisper-*   # speech models
cd .. && rm -rf whisper-ank                                 # the app itself
```

Then remove WisperAnk (or your terminal) from the Microphone, Input Monitoring and
Accessibility lists in **System Settings → Privacy & Security**.

---

## Privacy

- Audio is recorded only while the hotkey is active. It is transcribed on your Mac and
  then deleted.
- WisperAnk only connects to the internet to download speech models (from Hugging Face), and,
  if you enable them, LanguageTool or Argos language packs.
- Your last 10 transcriptions are kept in memory for the replay hotkey and are gone when
  you quit. Transcriptions are also written to `dictation.log` in the app folder. Delete
  that file whenever you like.

---

## Development

```bash
./install.sh --skip-model
./venv/bin/python -m pytest                       # run the test suite
./venv/bin/python -m pytest --cov=whisper_dictation
./venv/bin/python dictation.py --no-gui           # run in the foreground with console output
```

How it works: `pynput` watches for the hotkey → `sounddevice` records 16 kHz audio →
`faster-whisper` transcribes it → text processors (dictionary, filler removal, snippets,
grammar, translation) clean it up → macOS `CGEvent`s type it into the focused app.
The menu bar app uses `rumps` and the Settings window uses AppKit via PyObjC.

```
whisper_dictation/
├── cli.py               command-line entry point
├── dictation_app.py     hotkey handling, recording, processing pipeline
├── menu_bar_app.py      menu bar icon and menu
├── settings_window.py   native Settings window (settings_form.py: its validation)
├── config.py            settings model; config_store.py saves it as JSON
├── keyboard.py          hotkey matching and a self-healing keyboard listener
├── audio_recorder.py    microphone capture
├── transcriber.py       faster-whisper wrapper
├── text_processors.py   dictionary, filler removal, snippets
├── grammar_corrector.py LanguageTool / Gramformer
├── translator.py        Argos Translate
├── text_typer.py        types text via CGEvents
└── app_identity.py      Dock name, icon and menu
```

Contributions are welcome. Please run the tests before opening a pull request.

## License

[MIT](LICENSE)

## Acknowledgements

[OpenAI Whisper](https://github.com/openai/whisper) ·
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[pynput](https://github.com/moses-palmer/pynput) ·
[sounddevice](https://github.com/spatialaudio/python-sounddevice) ·
[rumps](https://github.com/jaredks/rumps)
