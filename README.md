<h1 align="center">🎙️ WisperAnk</h1>

<p align="center">
  <b>Talk instead of typing, in any Mac app.</b><br>
  Hold a key, speak, release. Your words appear at the cursor.<br>
  Free, open source, and nothing you say leaves your Mac.
</p>

<p align="center">
  <img alt="macOS 13 or newer" src="https://img.shields.io/badge/platform-macOS%2013%2B-blue">
  <img alt="Python 3.10 to 3.14" src="https://img.shields.io/badge/python-3.10--3.14-green">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-orange">
</p>

<p align="center">
  <img src="assets/demo.svg" width="880" alt="Illustration: hold Option+D, speak, release, and your words are typed into the app you are using">
</p>

```bash
curl -fsSL https://raw.githubusercontent.com/a2ankitrai/wisper-ank/master/install.sh | bash
```

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#using-it">Using it</a> ·
  <a href="#settings">Settings</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#privacy">Privacy</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#development">Development</a>
</p>

## Why WisperAnk

- 🔒 **Private.** Speech recognition runs on your Mac. No account, no API key, no subscription.
- ⚡ **Fast.** On Apple Silicon it uses the GPU: a minute of speech becomes text in about 2 seconds
  (M4 Pro, `small` model; [more timings](#long-dictations)).
- ⌨️ **Works in any app** with a text cursor: editors, browsers, Slack, terminals.
- 📖 **Learns your words.** Add names and jargon to a [personal dictionary](#personal-dictionary),
  and [snippets](#snippets) for text you type often.
- 🌍 **99 languages,** speech that mixes languages, and translation into English.
- ✨ **Optional extras:** grammar correction and offline translation into other languages.

<p align="center">
  <img src="assets/how-it-works.svg" width="880" alt="Hold the hotkey, record, transcribe with Whisper on the GPU, clean up the text, type it at your cursor. Everything stays on your Mac.">
</p>

---

## Install

Open **Terminal** (press `⌘ Space`, type *Terminal*, press Return), paste this line and press Return:

```bash
curl -fsSL https://raw.githubusercontent.com/a2ankitrai/wisper-ank/master/install.sh | bash
```

That's it. The installer takes a few minutes the first time. It:

1. downloads WisperAnk to `~/.wisperank`
2. finds a compatible Python, or installs one with Homebrew
3. installs everything WisperAnk needs into a private environment (nothing system-wide)
4. downloads the default speech model (~150 MB)
5. adds **WisperAnk** to your Applications folder (`~/Applications`) and starts it

You can run the same line again at any time: it updates WisperAnk and repairs the install.

### Requirements

| | |
|---|---|
| **Mac** | Apple Silicon (M1 or newer) recommended. Intel Macs work but transcribe more slowly. |
| **macOS** | 13 Ventura or newer |
| **Homebrew** | Recommended: the installer uses it to install Python. Get it from [brew.sh](https://brew.sh). |
| **Apple developer tools** | Used to build the WisperAnk app. Homebrew already installs them; otherwise the installer opens Apple's installer for you. |
| **Disk** | ~300 MB, plus 150 MB – 3 GB for the speech model you choose |
| **Memory** | 4 GB minimum; 8 GB or more for the `medium` / `large-v3` models |
| **Internet** | Only during installation and the first time a model is used |

> **No Homebrew?** Either install it from [brew.sh](https://brew.sh) (one command), or install
> Python 3.13 from [python.org](https://www.python.org/downloads/macos/). Then run the install
> line again. Apple's built-in Python (3.9) is too old; the installer tells you if that's
> all it finds.

<details>
<summary>Prefer to clone the repository yourself?</summary>

```bash
git clone https://github.com/a2ankitrai/wisper-ank.git
cd wisper-ank
./install.sh
```

The folder can live anywhere. The app runs the code from that folder, so if you move it,
run `./install.sh` again. Use `./start_dictation.sh` and `./stop_dictation.sh` to start
and stop it from the terminal.
</details>

---

## First launch: allow permissions

macOS protects the microphone and keyboard, so WisperAnk needs your OK for three things. On
first launch a **Set up WisperAnk** window lists them; click each button and allow it:

| Permission | Why it's needed | Without it |
|---|---|---|
| **Microphone** | to hear you | recordings are silent ("No speech detected") |
| **Input Monitoring** | to notice the `⌥D` hotkey | pressing the hotkey does nothing |
| **Accessibility** | to type the text into other apps | transcription works but no text appears |

For Input Monitoring and Accessibility, macOS opens **System Settings**. Switch **WisperAnk**
on there; macOS may ask for your Mac password. Then click **Restart WisperAnk** in the setup
window. The window shows ✅ next to each permission once it's granted.

You can reopen the window at any time from the menu bar: **🎙️ → Permissions…**. While
something is missing, the menu bar icon shows ⚠️.

> **"It's switched on in System Settings, but WisperAnk still shows ⚠️."** That entry belongs
> to an older copy of the app (macOS forgets permissions whenever an unsigned app is updated).
> Click **Reset permissions** in the setup window and allow them again when asked.

---

## Using it

1. Click where you want the text to go.
2. **Hold `⌥D`.** You hear a *tink* and the menu bar icon turns 🔴.
3. Speak.
4. **Release.** You hear a *pop*, the icon shows 💬 while it transcribes, and the text is typed.

| Menu bar icon | Meaning |
|---|---|
| 🎙️ | Ready |
| 🔴 | Recording |
| 💬 | Transcribing |
| ⏳ | Loading the speech model (the first time, it downloads it) |
| ⚠️ | Needs your attention. Click it to see what's wrong. |

The first line of the menu always says what WisperAnk is doing, or what went wrong (for
example *"No speech detected. Check the microphone…"*).

| Action | How |
|---|---|
| Record (push-to-talk) | hold `⌥D` |
| Retype the last transcription | `⌃⌥V` (Control+Option+V) |
| Settings | menu bar 🎙️ → **Settings…**, or click WisperAnk in the Dock |
| Start automatically when you log in | menu bar 🎙️ → **Start at Login** |
| Quit | menu bar 🎙️ → **Quit WisperAnk** |
| Start again later | open **WisperAnk** from Spotlight, Launchpad or `~/Applications` |

**Toggle mode.** If holding keys during long sentences is tiring, choose menu bar 🎙️ →
*Recording Mode*: then press `⌥D` once to start and again to stop. A recording left on by
accident stops after 10 minutes; its text isn't typed, but the replay hotkey types it.

**If you switch apps while text is being typed,** WisperAnk stops typing so the rest
doesn't land in the wrong window. Press `⌃⌥V` in the right place to type it again.

### Long dictations

WisperAnk transcribes after you stop, so the longer you speak, the longer you wait. Measured
on an M4 Pro with the `small` model and Gramformer:

| You speak for | Transcribe | Grammar | Type it out | Total wait |
|---|---|---|---|---|
| 1 minute | 2 s | 2 s | 10 s | about 15 s |
| 3 minutes | 6 s | 7 s | 29 s | about 45 s |
| 10 minutes (estimated) | 30 s | 25 s | 1.5 min | about 2.5 min |

Nothing is typed until you stop, so you can switch between apps while you speak. Go to the
app you want the text in before you stop. Grammar correction runs on the CPU, so it takes
longer while other apps keep the Mac busy.

- **Up to about a minute** at a time feels quick. Past three minutes the wait is noticeable.
- **In toggle mode, 10 minutes is the limit.** Recording then stops with the usual *pop*, and
  anything you say after it isn't recorded. The text is kept, not typed: press the replay
  hotkey (`⌃⌥V`) to type it.
- **For an essay or blog post, dictate a paragraph at a time.** There's no limit on the number of
  paragraphs, and you can start the next one while the last is still being transcribed: they
  are typed in order. Stay in the same app, because switching away stops the typing.
- Only the last 10 dictations are kept for replay, and they're gone when you quit.

Without grammar correction the wait is shorter.

**Tips for good results**

- Pause briefly after pressing the hotkey, and release it just after you finish speaking.
- Whisper adds punctuation and capitalisation from your phrasing. Speak in full sentences.
- For names and jargon, add them to your [dictionary](#personal-dictionary).

---

## Settings

Open **menu bar 🎙️ → Settings…**, change what you need, and press **Save**. Changes apply
immediately and are remembered (in `~/.whisper_dictation/config.json`). Choosing a larger
model downloads it when you press Save, which can take a while.

| Setting | What it does |
|---|---|
| **Model size** | Speed vs. accuracy (see the table below). Default: `base` |
| **Language** | The language you speak, or *Auto-detect*. Default: English |
| **Multilingual** | For speech that mixes languages in one sentence (e.g. English + Hindi) |
| **Translate to English** | Speak any language, get English text. Not with the `large-v3-turbo` model ([why](#choosing-a-model)) |
| **Target language** | Translate English output into another language ([needs an extra](#optional-extras)) |
| **Grammar engine** | Optional grammar correction ([needs an extra](#optional-extras)) |
| **Remove fillers** | Removes hesitation sounds: "um", "uh", "erm", "hmm". Real words like "like" or "well" are kept. |
| **Hotwords** | Comma-separated names and terms to help recognition |
| **Dictionary** | Opens your [personal dictionary](#personal-dictionary) |
| **Snippets** | Opens your [snippets](#snippets) file |
| **Audio feedback** | Start/stop sounds |
| **Record hotkey** | e.g. `alt+d`, `ctrl+shift`, `cmd+alt+r`. Modifiers: `cmd`, `shift`, `ctrl`, `alt` (Option) |
| **Recording mode** | `push_to_talk` (hold) or `toggle` (press to start, press to stop) |
| **Replay hotkey** | Retypes the last transcription. Default `ctrl+alt+v` |

### Choosing a model

| Model | Download | Speed | Accuracy | Good for |
|---|---|---|---|---|
| `tiny` | 75 MB | fastest | ★★☆☆☆ | older Macs, quick notes |
| `base` | 150 MB | fast | ★★★☆☆ | **default**, everyday use |
| `small` | 480 MB | medium | ★★★★☆ | noticeably better accuracy |
| `medium` | 540 MB | slow | ★★★★☆ | accents, mixed languages |
| `large-v3-turbo` | 570 MB | medium | ★★★★★ | **best choice on a fast Mac**: close to `large-v3`, much faster |
| `large-v3` | 1.1 GB | slowest | ★★★★★ | best accuracy, if you can wait |

On Apple Silicon, `small` is a good balance. On an M4 Pro, a minute of speech took about 2 s with
`small` and 6 s with `large-v3-turbo`, which made fewer mistakes.

**`large-v3-turbo` can't translate.** It wasn't trained for *Translate to English* and may leave
the text in the language you spoke. Use `small`, `medium` or `large-v3` for that.

Models run on the GPU on Apple Silicon. Intel Macs, and the *Multilingual* setting, use the
CPU, which is slower and downloads its own copy of the model (up to 3 GB).

### Personal dictionary

Fix words Whisper keeps mishearing. Open it from **Settings → Open dictionary file…** and write
one `heard=correct` entry per line:

```
# heard=correct
kubernetis=Kubernetes
get hub=GitHub
```

Matching ignores case and only replaces whole words. The correct spellings are also passed to
Whisper as hints. Press **Save** in Settings after editing.

### Snippets

Say a trigger word (or "insert" plus the trigger) to type a block of text. Open the file from
**Settings → Open snippets file…** and write one `trigger=text` per line, using `\n` for a
line break:

```
signature=Best regards,\nJane Doe
address=1 Main Street, Springfield
```

Press **Save** in Settings after editing.

### Command-line options

When starting from a terminal you can override settings for that run, e.g.
`./start_dictation.sh --model small`. Options are applied on top of your saved settings
and aren't saved (unless you press **Save** in Settings during that run).
Run `~/.wisperank/venv/bin/python ~/.wisperank/dictation.py --help` for the full list.
`--no-gui` runs WisperAnk in the terminal without the menu bar icon.

---

## Optional extras

Each of these needs one extra install step. Do it, then select the feature in Settings.
The commands assume the default install location `~/.wisperank`.

**Grammar correction: LanguageTool** (rule-based, fast). Needs Java; it downloads about
250 MB the first time it's used.

```bash
brew install openjdk
```

**Grammar correction: Gramformer** (AI-based; ~2 GB including PyTorch and its model; adds
about half a second per dictation, and the first use downloads the model):

```bash
~/.wisperank/venv/bin/pip install torch git+https://github.com/PrithivirajDamodaran/Gramformer.git
~/.wisperank/venv/bin/python -m spacy download en_core_web_sm
```

**Translation from English into another language** (Argos Translate, offline). Each
language pack (~100 MB) downloads the first time it's used.

```bash
~/.wisperank/venv/bin/pip install argostranslate
```

---

## Troubleshooting

**Start with the menu bar.** The first line of the 🎙️ menu says what's wrong. For more
detail, choose **🎙️ → Open Log**.

#### There's no 🎙️ in the menu bar
WisperAnk can be running (the hotkey works, the orange microphone dot appears) while its
icon is hidden. Check, in order:
- **System Settings → Menu Bar → Allow in the Menu Bar:** switch WisperAnk on if it's listed.
- **Menu bar managers** (Hidden Bar, Bartender, Ice): open their hidden section, then hold
  **⌘** and drag 🎙️ to the visible side.
- **macOS 26 can get stuck** hiding one app's icon for good, even after a restart. Updating
  WisperAnk (run the install line again) moves it to a fresh identity that macOS shows again.

#### The menu bar icon shows ⚠️ "Needs permission"
Choose **🎙️ → Permissions…** and allow what's listed. If a permission is already switched on
in System Settings but still shows ⚠️, click **Reset permissions** and allow it again
(see [above](#first-launch-allow-permissions)).

#### Pressing the hotkey does nothing
- Check the menu for a permission warning (Input Monitoring).
- **"Hotkey blocked by Secure Input"**: while a password field is focused, or an app such as a
  password manager or a terminal's *Secure Keyboard Entry* holds Secure Input, macOS blocks
  all hotkey apps. Leave the password field or quit that app. If it stays stuck, lock and
  unlock the screen.
- Another app may use the same shortcut. Pick a different **Record hotkey** in Settings.

#### Recording works, but no text appears
- Accessibility permission is missing (the menu says so).
- Make sure a text field had focus when you released the hotkey.

#### "No speech detected"
- Microphone permission is missing, or the wrong input device is selected. Check
  **System Settings → Sound → Input**. The macOS microphone indicator stays on while
  WisperAnk runs; that's expected.

#### The installer says no compatible Python was found
Install [Homebrew](https://brew.sh) and run the install line again. It installs Python for you.

#### Installation fails while building `pyobjc-core`
The environment was created with Apple's old Python 3.9. Run `rm -rf ~/.wisperank/venv` and
run the install line again.

#### WisperAnk asks for permissions again after an update
Expected: WisperAnk isn't signed with a paid Apple developer certificate, so macOS treats each
updated version as a new app. Allow the permissions once more. (Routine Homebrew updates of
Python don't affect WisperAnk.)

#### "WisperAnk needs a quick repair"
The Python it was installed with was removed (for example `brew uninstall`, or a switch to a
new Python version). Run the [install line](#install) again.

#### Transcription is slow
Choose a smaller model in Settings. On Apple Silicon, make sure Terminal isn't running under
Rosetta when you install (`uname -m` should print `arm64`).

#### "Couldn't download the speech model"
Check your internet connection and free disk space. WisperAnk retries on your next dictation.
To clear a broken download:
```bash
rm -rf ~/.cache/huggingface/hub/models--ggerganov--whisper.cpp
rm -rf ~/.cache/huggingface/hub/models--Systran--faster-whisper-*
```

#### The app is frozen
Choose **🎙️ → Restart WisperAnk**. If the menu doesn't respond:
```bash
kill -USR1 $(cat ~/.whisper_dictation/wisperank.pid)   # writes a diagnostic dump to the log
~/.wisperank/stop_dictation.sh && open ~/Applications/WisperAnk.app
```

Still stuck? [Open an issue](https://github.com/a2ankitrai/wisper-ank/issues) and include
the last 50 lines of the log (**🎙️ → Open Log**).

---

## Updating and uninstalling

**Update:** quit WisperAnk, then run the [install line](#install) again (or `./install.sh` in
your clone after `git pull`). macOS may ask for the permissions again.

**Uninstall:**

```bash
~/.wisperank/stop_dictation.sh
tccutil reset All local.wisperank.app                      # its permission entries
rm -rf /Applications/WisperAnk.app ~/Applications/WisperAnk.app ~/.wisperank   # the app
rm -rf ~/.whisper_dictation                                # settings, dictionary, snippets
rm -f  ~/Library/LaunchAgents/local.wisperank.plist        # "Start at Login"
rm -rf ~/.cache/huggingface/hub/models--ggerganov--whisper.cpp        # speech models
rm -rf ~/.cache/huggingface/hub/models--Systran--faster-whisper-*
```

---

## Privacy

- Audio is recorded only while the hotkey is active. It is transcribed on your Mac and
  then deleted.
- WisperAnk only connects to the internet to download speech models (from Hugging Face),
  and LanguageTool or Argos language packs if you enable them.
- What you dictate is **not** written to the log; only its length is. The last 10
  transcriptions are kept in memory for the replay hotkey and are gone when you quit.
  (For debugging, start it with `WISPERANK_LOG_TEXT=1` to log the text.)
- The log (`dictation.log` in the install folder) holds status messages only and starts over
  when it reaches 5 MB.

---

## How it works

1. **Hotkey.** A keyboard listener (`pynput`, on a macOS event tap) watches for the
   hotkey. If the tap dies, or permissions are granted after it started, it is
   rebuilt automatically.
2. **Recording.** `sounddevice` captures 16 kHz mono audio. The microphone opens on
   the first dictation and stays open so the next one starts instantly. It is
   released 2 minutes after the last dictation, which turns off macOS's orange
   microphone dot.
3. **Transcription.** `whisper.cpp` turns the audio into text on the Mac's GPU. If the
   GPU can't be used, `faster-whisper` does it on the CPU (`WISPERANK_CPU=1` forces this). The
   model loads in the background at startup; the first run downloads it.
4. **Clean-up.** The text passes through processors, in order: personal dictionary,
   filler removal, snippets, grammar (optional) and translation (optional).
   Gramformer corrects one sentence at a time, because its model can only write a
   short piece of text in one go.
5. **Typing.** The result is typed into the focused app with macOS keyboard events
   (`CGEvent`). Typing stops if you switch to another app partway through.

**The app and macOS permissions.** macOS grants Microphone, Input Monitoring and
Accessibility to a specific app. `build_app.sh` builds `WisperAnk.app` around a small
compiled launcher (`macos/launcher.c`). The launcher runs Python inside the app's own
process, so the permissions you grant to WisperAnk apply to what actually runs. The
app is signed locally. macOS ties permissions to that exact build, so the build
script leaves an unchanged app alone and only asks for permissions again after a
real rebuild.

**Interface.** The menu bar icon uses `rumps`. The setup and Settings windows are
native AppKit windows built with PyObjC. Settings are saved as JSON in
`~/.whisper_dictation/`.

### Project layout

```
install.sh                 one-line installer (Python, virtual environment, app, model)
build_app.sh               builds and signs WisperAnk.app
start_dictation.sh         start WisperAnk (stop_dictation.sh to stop it)
dictation.py               entry point
macos/launcher.c           the app's executable: runs Python in-process
whisper_dictation/
├── cli.py                 command-line options, single-instance guard
├── dictation_app.py       hotkey handling, recording, processing queue, status
├── menu_bar_app.py        menu bar icon and menu
├── permissions.py         check / request / reset macOS permissions
├── permissions_window.py  the "Set up WisperAnk" window
├── settings_window.py     native Settings window (settings_form.py: its validation)
├── config.py              settings model; config_store.py saves it as JSON
├── login_item.py          "Start at Login"
├── keyboard.py            hotkey matching and a self-healing keyboard listener
├── audio_recorder.py      microphone capture and idle release
├── audio_feedback.py      start and stop sounds
├── transcriber.py         loads the speech model and transcribes
├── gpu_model.py           whisper.cpp on the GPU
├── text_processors.py     dictionary, filler removal, snippets
├── grammar_corrector.py   LanguageTool / Gramformer
├── translator.py          Argos Translate
├── text_typer.py          types text via CGEvents
└── app_identity.py        Dock name, icon and menu
assets/                    images used in this README
tests/                     pytest suite
```

---

## Development

```bash
git clone https://github.com/a2ankitrai/wisper-ank.git && cd wisper-ank
./install.sh --skip-model --no-start
./venv/bin/python -m pytest                       # run the test suite
./venv/bin/python dictation.py --no-gui           # run in the foreground with console output
```

Contributions are welcome. Please run the tests before opening a pull request.

## License

[MIT](LICENSE)

## Acknowledgements

[OpenAI Whisper](https://github.com/openai/whisper) ·
[whisper.cpp](https://github.com/ggml-org/whisper.cpp) ·
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[pynput](https://github.com/moses-palmer/pynput) ·
[sounddevice](https://github.com/spatialaudio/python-sounddevice) ·
[rumps](https://github.com/jaredks/rumps)
