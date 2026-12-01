<p align="center">
  <img src="assets/logo.png" width="150" alt="MouseReader">
</p>

<h1 align="center">MouseReader</h1>

<p align="center"><b>Your computer reads to you.</b></p>

Reads whatever you highlight, out loud, anywhere on your computer.
Offline. Free. Windows, Mac, Linux. A click anywhere stops it.

Every other reader asks you to copy, paste, open a window, pick a voice.

MouseReader just watches for a highlight. A word, a sentence, a paragraph — it
starts talking in about a second, on an ordinary laptop, with no graphics card.
When you stop, it forgets.

And the other way round: press **Talk**, speak, and the words appear, ready to
copy.

It will not sound like a person reading a novel. Nothing that runs on your own
machine does yet. What it does better is leave you where you were — reading, not
managing an app.

## Get it

Look at the **Releases** page on the right, pick your computer:

| Your computer | File | Then |
| --- | --- | --- |
| Windows | `MouseReader.exe` | Double click. That is all. |
| macOS | `MouseReader.dmg` | Open it, drag MouseReader to Applications. First time: right-click, Open. |
| Linux | `MouseReader` | Make it executable, double click. |

The voice is inside each one, so there is nothing else to download and nothing
to set up. It works with no internet connection.

On Linux only, one small program has to be on the machine for it to hear
anything: `xclip` or `xsel`. `sudo pacman -S xclip` on Arch, `sudo apt install
xclip` on Ubuntu and Debian. Without one the window opens and stays silent.

## What it reads

- **Linux** — what you highlight, with no key press.
- **Windows** — what you highlight: when you let go of the mouse after
  dragging across words, the app asks the program to copy them, then reads
  them. What you copy the normal way works too. Terminals are left alone.
- **macOS** — what you copy. Apple has no free way to read a highlight, and
  the workaround needs the Accessibility permission.

That is the one honest difference between the three: on Linux you never have
to press anything, on Windows the app presses copy for you, on macOS you do.

A click anywhere stops the talking.

## The other direction: talk, then copy

The **Talk** tab does the opposite job. Press Talk and say what you want: the
words appear in the box as you speak, red lines under anything spelled wrong,
and right-click gives you the right ones. Press Stop, then the big **Copy**
button.

Paste them anywhere: a chat, a form, a site that will not let the words out.

The first time it listens it fetches a small listening model, about 75 MB, and
keeps it on your computer. Nothing is sent anywhere.

## In the window

On, off, which voice, speed, volume, how long it waits before speaking, and
what it listens to. Settings save as you change them. Closing the window hides
it in the tray; it keeps reading. On a desktop with no tray, closing the window
closes the app.

## Run it from the source

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./mousereader
```

The first run fetches the voice once (about 340 MB) from the address in
`src/mousereader/fetch_voice.py`. After that it needs no internet at all.

On Linux, Qt sometimes wants `libxcb-cursor0`: `sudo apt install libxcb-cursor0`
on Ubuntu or Debian. Without it the window refuses to open with an error about
`xcb`. The one-file build is not tested on a system missing it.

## Build the one-file app

There is a script for each system in `build/`. They need
[PyInstaller](https://pyinstaller.org) and produce `dist/MouseReader`.

GitHub also builds all three for you, on its own machines, when you push a tag
that starts with `v` (see `.github/workflows/build.yml`).

## The voice

[Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) by hexgrad, Apache-2.0,
run with [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT).
It runs on the processor, so no graphics card is needed, and it makes speech
faster than it plays.

## Licence

MIT for this app. The voice keeps its own licence, credited above.
