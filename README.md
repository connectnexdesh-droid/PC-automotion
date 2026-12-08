# PC Automation

A Windows 10/11 desktop application for recording and replaying mouse and keyboard actions.

## Features

- Record mouse movement, clicks, scrolling, keyboard presses and releases.
- Preserve the timing between recorded actions.
- Pause and resume recording or playback.
- Emergency stop with F12.
- Save recordings as local JSON macro files.
- Replay at 0.5x, 1x, 1.5x or 2x speed and repeat a macro.
- Rename and delete saved macros.
- Edit individual actions, adjust their timing and values, remove actions, and reorder actions.
- Modern, light desktop interface.

## Privacy and safety

Keyboard recording can capture passwords, private messages and other sensitive information. The app displays a warning before each recording. Only record sessions and applications you control. Recordings are stored locally in:

%USERPROFILE%\Documents\PC Automation\Macros

The app does not upload recordings or send input data over the network. Use the visible recording indicator and F12 emergency stop. Do not use the recorder to collect another person's activity without their knowledge and permission.

## Run from source

1. Install Python 3.10 or newer on Windows.
2. Open a terminal in this repository.
3. Create and activate a virtual environment:

   ~~~powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ~~~

4. Install dependencies:

   ~~~powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ~~~

5. Start the app:

   ~~~powershell
   python -m app.main
   ~~~

## Build a Windows executable

Run build_windows.bat.

The executable will be created at dist\PC Automation.exe.

A Windows build also runs automatically through GitHub Actions after pushes to main. Open the repository's Actions tab, select Build Windows Desktop App, open the latest successful run, and download the PC-Automation-Windows artifact.

## Project structure

~~~text
app/
  core/
    player.py
    recorder.py
    storage.py
  ui/
    main_window.py
  main.py
.github/
  workflows/
    windows-build.yml
requirements.txt
build_windows.bat
~~~

## Current scope

This is the first usable MVP. It records and replays standard desktop mouse and keyboard input. Some applications that run elevated (as Administrator), secure desktop screens, games with raw-input controls, remote sessions, and protected system dialogs may require matching permissions or may not accept simulated input. Run this app at the same privilege level as the target application when appropriate.

## License

MIT
