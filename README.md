<div align="center">

<img src="vorschau/symbol.png" width="96" alt="">

# TFD Assistant

Tells you which card fits best in The First Descendant.

[<img src="vorschau/download.svg" alt="Download">](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest)

Windows 10, 11, Linux (test) | [Deutsch](README.de.md)

</div>

> [!WARNING]
> **Not approved by Nexon yet.** Nexon support has neither approved nor confirmed the app so far. Nobody can guarantee that it does
> not break any rules. In the worst case, your account gets banned. Until it is approved, you use it at your own risk, and it is best
> to use it only now and then, not all the time. Read more under [Risk](#risk).

Free app for The First Descendant on Windows 10 and 11. In Trials, it reads the offered cards (Variable Codes) with Windows text
recognition and shows which one fits best. It runs on your PC, with no account and no running costs. This is a player-made
project and not affiliated with Nexon.

- **Card tips in the game:** as frames and labels on top of the cards or by voice, in German and English.
- **Learns from you:** your good and bad runs change how the app rates cards.
- **Arsenal and top builds:** every weapon with Nexon's values and more than 100 player builds, each with its source.
- **Builds in the game:** "Show in game" writes the module names on the empty slots, and Ancestors modules are rated good, okay or bad for your build.
- **Ask questions:** a chat answers questions about builds, weapons, cards, Descendants and the game, in German and English, with sources.
- **Damage tracking:** reads the total damage from your recording and shows your progress (needs ffmpeg, and on Windows an AMD graphics card).
- **Share runs if you like:** helps with statistics and better tips. Off until you turn it on yourself.
- **Users online:** shows how many people have the app open right now.
- **Updates itself:** new versions arrive in the background and install when you close the app.

!["Live" page: the app suggests the middle one of three cards](vorschau/live-en.png)

| Top builds | Damage |
|---|---|
| !["Top builds" page: a build with weapons, modules and source](vorschau/top-builds-en.png) | !["Damage" page: total damage, cards in the run and progress](vorschau/schaden-en.png) |

The pictures show sample data. Characters, weapons and icons belong to Nexon.

## Install

1. Download the latest `TFD-Assistant-….exe` under [Releases](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest) and open it.
2. The app isn't signed with a purchased certificate, so Windows may say "Windows protected your PC". Continue with "More info" and
   "Run anyway". Only download the file from here.
3. The first start needs internet to load Nexon's game data.

You need neither Python nor administrator rights. To remove the app, open "Settings", "Apps" in Windows and find TFD Assistant. Your
runs, videos and settings stay unless you explicitly choose otherwise.

### Linux (test)

> The Linux version is new and has only been tested with a simulated game window so far, not with the real game under Proton.
> The [risk](#risk) is the same here.

1. Get the file ending in `-linux.tar.gz` from the [download page](https://github.com/works-on-my-toaster/TFD-Assistant/releases/latest) and unpack it.
2. Open a terminal in the `TFD-Assistant` folder and run `./tfd-assistant.sh`. After that, the app is in your start menu too.

The first start downloads about 400 MB (Python and packages from GitHub and PyPI) and needs about 1.5 GB of space. It changes nothing on
your system and needs no `sudo`. If a library is missing, the script names the command to install it. It runs on 64-bit PCs with X11, or Wayland with XWayland.

- **Different from Windows:** there are no automatic updates, no sharing of runs and no "Users online". For a new version, download
  the package again. Your data stays.
- **Steam Deck:** the overlay probably doesn't show in Gaming Mode. Use Desktop Mode.
- **Black boxes around the effect timers:** on plain X11, the compositor has to be on.
- **Your data** is in `~/.local/share/tfd-assistant`. To remove the app, delete this folder, the unpacked folder and
  `~/.local/share/applications/tfd-assistant.desktop`.

### Updates

The app checks for a new version at startup and every four hours after that. It downloads it in the background, slowly while you
play so your connection stays free, and installs it when you close the app. "Settings" shows the status and lets you restart right
away. Every version is signed, and the app won't install one that was tampered with. It sends nothing about you.

As with any internet connection, the app's server sees your IP address. It only uses it briefly to limit abuse and does not
write it down.

## Use

1. Start the game in borderless window mode.
2. Open `TFD Assistant` from the Start menu.
3. The app starts in German. For English, open "Einstellungen" at the bottom left and click "English".
4. On the "Build" page, choose your Descendant, main weapon and playstyle, then switch to the game. Under "What matters to you" you
   can mark what is important or doesn't matter (such as skill 3, crit, magazine). The app remembers this per Descendant and playstyle.
5. When the game shows "Mission Complete" at the end, the app notices that the run is over and asks how it was. A small card
   slides in at the top right of the game: thumbs up with F9, thumbs down with F10. You can also answer later in the app. Your next run is counted separately either way.
   If the app missed the end, it splits runs in Trials as soon as the round number drops, otherwise after 20 minutes without a card.
   You can also end a run yourself with "Good run" or "Bad run".
   Wrong click? "Undo" brings the run back until you pick the next card. Two clicks on a card under "This run" remove it if it
   was noted by mistake.

While no card selection is open in the game, "Live" shows your success rate, your best damage, the cards from your good runs,
your loadout and a build idea for your Descendant. The "Help" page in the app explains how to start, what the colors mean and
what to do when no tip shows up.

`Ctrl+K` or "Search" at the top left searches everything: pages, Descendants, weapons, modules, builds, help and settings.
Enter opens the first match, and the arrow keys move through the list.

The app sees from the card selection whether you play Trials or Onslaught. You can also switch it at the
top of "Live". In Onslaught, every card can be refreshed twice: the app shows which card to keep,
which one to refresh and how many refreshes the others have left. "Reroll" sets how long it does so. It knows 48 cards by name (estimated points) and rates the others by their text. Each mode has its own run.

Recognition is only tested with the game in English. "Language" only changes the app. F7 to F10 only work while the game or
the app is in front.

| Key | Effect |
|---|---|
| **F7** | Start and stop recording |
| **F8** | Rate now |
| **F9** | Switch playstyle (Weapon/Skill), after a run: it was good |
| **F10** | Took another card: press until the right one is shown. After a run: it was bad |

Tips come as an overlay or by voice. The app downloads a voice the first time you pick it (Thorsten and LJSpeech 114 MB each, the other
English ones 354 MB in total). After that it works offline. Set the language (German/English), voice (nine English, one German), speed and
volume on the "Settings" page. You hear a sample after every change to the voice and with "Test voice".
You can also pick one of five designs there: Reticle (the default), Premiere, Card table, Gauge (light) or Scoreboard. Each has its own cards, navigation and fonts. "Test overlay" shows an example, even without the game.
"Size" makes everything in the app smaller or larger. The window opens again where it was last.

Pictures come from Nexon. After the first start, the app loads them onto your PC in the background (about 1,300 files, roughly a
40 MB download, shrunk to about 12 MB). After that they show up at once. If one is missing, you see the first letter instead.

### Runs

The "Runs" page shows your last 100 runs and how many of them were good, in total and by Descendant. Click a Descendant to see
only those runs. "What the app has learned" lists the cards that gain or lose points because of your runs. Use the thumbs next
to each run to change your verdict later. Runs you have not rated yet are at the top. Click a run to see its cards or delete it.

### Share runs

You can turn on "Share runs" under "Settings". The app then sends your runs and damage values to its server, encrypted. The server
stores them and evaluates them automatically, so they can become statistics and better tips later. This is voluntary and off until you
turn it on. You can turn it off there at any time.

- **Included:** date, Descendant, weapon type, playstyle, game mode, cards, loadout, result, duration and damage, plus the app's
  version and a random number. The server uses that number to find your runs again if you want to delete them.
- **Not included:** your name, your account, times of day, images and videos.
- **Deleting:** while sharing is on, deleting or changing a run in the app does the same on the server. "Delete shared runs" removes everything
  there at once and turns sharing off. The runs stay on your PC. If you want to remove the app, delete your shared runs first, because
  afterwards nobody knows the number for them anymore.

### Users online

You can turn this off during installation or with "Count me as a user" under "Settings". Then the app doesn't check in and you don't see the number.

The bottom left and "Settings" show how many people have the app open right now. For this, every app checks in with the server once a
minute, encrypted and with a random number. If the app was closed for more than three minutes, it gets a new one. The server does not
write it down, forgets it after a few minutes and only reveals the total.

### Descendants

Every Descendant has a page with tier, stats at level 40, skills, builds, exclusive modules, videos and your runs with them.
Open it from the search, from the tier list on "Top builds" or with "Details" on the "Build" page.

### Your data

- Everything that belongs to you is in `%LOCALAPPDATA%\TFD Assistant` (type that into the Explorer address bar). Updates don't touch it.
- Once a day the app saves a backup of your settings, runs and damage numbers in `sicherungen/`. The last 14 are kept. Videos
  are not included.
- Restore a backup under "Settings". The app first backs up the state you had before.
- "Reset runs" deletes all runs. The app makes a backup before that too.
- If something doesn't work, "Problem report" copies the version, your settings and the latest errors to the clipboard. It
  doesn't contain your Windows name. All errors are in `protokoll.txt`.

### Arsenal

The "Arsenal" page shows every weapon with Nexon's values at level 100, without modules. You can search, filter, sort and
compare up to three weapons. Click a weapon for its values, ability, builds, ratings, changes and videos. The app reloads
the values once a day at most. `Esc` or `Alt+Left` goes back, `/` or `Ctrl+F` jumps to the page's search.

### Loadout

On the "Build" page, "Loadout" lets you put together modules and three weapons with their modules for each Descendant.
"Use as loadout" on a top build fills it in and replaces the current one. The app saves it in your settings but changes nothing in the game.

"Show in game" helps you put the modules in: open the Descendant's modules in the game, and the empty slots show the names from your
loadout. Each name disappears once its module is in. The app only shows them, you put them in yourself. If a slot already has a
socket type from crystallization, it gets a module that fits. This also works for weapons: use the button on any weapon build in the
arsenal, or give the weapons in your loadout modules. The same button turns it off again. So far this has only been tried with the English
game, and the weapon page only with a picture. Below the modules you also see which random stats on the Ancestors module are good, okay or
bad for the build, with the source. Hover over such a module in the game and the rating appears next to it. You can turn that off in the
settings.

Under "Saved", you can keep as many builds as you like, each with its own name. A build remembers the Descendant, playstyle,
weapon type and loadout. "Load" brings it all back, and saving under the same name overwrites a build.

### Top builds

The "Top builds" page shows what players published online: builds, Descendant and weapon ratings, patch changes, tips and
videos, each with date and source. Older builds and builds outdated by patches are marked. None of it was tested by us.
The collection is stored in `builds.json` (as of December 25, 2026, patch 1.4.12) and doesn't update by itself.

### Ask

On the "Ask" page, you ask a question in your own words, in German or English. The chat answers in the language you write in. It knows
the app's data plus almost 500 general answers about the game, such as getting started, modules, Colossi, Trials, trading and
technical problems. The sources are listed on the right. It also remembers what you are talking about: after "How do I unlock Ines?", it
understands "Is she good?" or "What about Keelan?".

- It looks up finished answers and writes nothing itself. If it doesn't know something, it says so or suggests similar questions.
- When you press the button, the app downloads 123 MB once from huggingface.co: a small language model that only interprets questions. It uses about
  200 MB of memory. Without it, the chat finds general answers only by similar words and offers them as buttons.
- Your questions stay on your PC. The app neither sends them anywhere nor saves them.
- The general answers are in `spielwissen.json` (as of December 27, 2026). They come from patch notes, guides and fan sites and may
  be outdated. If an answer has only one source, the chat says so.

### Effect timers

Left below the middle of the screen, the game shows your running effects as small icons. The "Timers" page puts
them on screen in large, with a bar and the seconds until they end. Shortly before the end the tile turns orange and blinks.

- New effects are added to the list by themselves while you play. The app reads their name when the game shows it. You can change it.
- Click an effect to put it on screen, drag it to move it. Set the size and the start of the warning for each one.
- The X deletes an effect from the list. It stays away until you bring it back with "Restore deleted".
- The app measures the seconds from the clock on the icon. It has to see the effect run out a few times first, until then it only shows the bar.
- To do this it reads only this one spot of the screen, ten times a second, while the game is in front. "Pause" or "Only with F8" turns it off.

### Measure your damage

Press F7 in the game, play your run, keep the result screen open for a few seconds and press F7 again. The app reads the
total damage from the video. The "Damage" page shows every run, your progress from three recordings on, and the average per
Descendant, weapon and playstyle. If the app
can't read the number reliably, it says "Not recognized". Then check with "Watch video" and enter it yourself. You can also
change numbers that were read wrong. "Delete" only removes the entry, not the video.

- Keep the app open until the damage shows up, otherwise it often stays "Not recognized".
- Needs ffmpeg 8.1 or newer (`winget install Gyan.FFmpeg`) and an AMD graphics card. On Linux, ffmpeg from your package manager is enough.
- Only the game window is recorded, without sound, for 2 hours at most. In-game chat is part of the picture.
- Videos are in `aufnahmen/` (about 45 MB per minute at most). The app doesn't delete them. The numbers are in `schaden.jsonl`.

### What the overlay shows

- **Green:** Take this card.
- **Yellow around the reroll button:** Reroll. The best fallback card is shown in the window. While several rerolls are
  left, the app suggests this even with a fairly good card. Set how often under "Reroll".
- **Yellow around a card:** No good card and no rerolls left. This one is the least bad.
- **Red:** Don't take. The drawback is shown on the label. Fewer rounds per magazine is ignored for Descendants who hardly run out of ammo (Raven, Gley, Serena, Ajax, Monet).

The app reads the remaining rerolls from the green dots.

### How cards are scored

- Cards that fix a value ("fixed at 100%") always get 0 points.
- Cards for skills of another element or type don't count for your Descendant. Cards for other ammo or another weapon
  type don't count for your main weapon. Exception: cards like "Fire Master" that boost every skill.
- Each thing you marked as important adds 2 points (4 at most), and drawbacks on it cost more. What doesn't matter counts
  neither as a benefit nor as a drawback.
- If a card lowers a value, that earns no points. If cards you already picked build on that value, the card loses many
  points.
- The card you click counts as taken, otherwise the one the mouse was last on, otherwise the recommended one. The app only watches for clicks while a card selection is open. Cards with the same traits (such as
  weak point) then get extra points.
- After a good or bad run, its cards count more or less for the same Descendant and playstyle, once there
  are both good and bad runs to compare. Delete single runs on the "Runs" page, all of them under "Settings".
- The points are in `karten.json` (transcendent cards) and `karten_module.json` (other cards, estimated from Nexon's data
  on modules of the same name). If you run the app from source, you can change them freely.

When you press F8, the app saves the picture as `letztes_bild.png` to help improve recognition. Anything on top of the game, such as a notification, is in it too. It stays on your PC and
is overwritten every time.

## From source

- Run: Python 3.12, `pip install -r requirements.txt`, then `start.bat`. Your data is then in the same folder. There are no updates, no
  "Share runs" and no "Users online" this way, because the app doesn't know any server when started from source.
- Build: `pip install pyinstaller`, install [NSIS 3](https://nsis.sourceforge.io), then run `python bauen.py`. The app's installer ends up in
  `fertig/`. To distribute your own updates, put your public key into `update.py` and the address into the environment variable `UPDATE_ADRESSE`.
  "Share runs" and "Users online" also need the certificate of a matching server in `UPDATE_ZERTIFIKAT`.
- Chat questions: after every change to the questions in `spielwissen.json`, run `python wissen_bauen.py` to recalculate `spielwissen.npy`.
  This needs the language model to be downloaded.
- Test: `python -m unittest`

## Risk

Nexon support has neither approved nor confirmed the app so far. Nexon punishes "unauthorized programs" with a permanent ban and does
not say publicly exactly what counts. This program does not access the game, but there is no guarantee. Until it is approved, you use
it at your own risk. Until then, it is best to use it only now and then, not all the time.

The overlay is on until you choose "Voice" or "App only". The app does the least with "App only" (nothing on top of the game, read the
tips on a second monitor for example) and "Only with F8" (screenshots for card recognition only when you press the key). Both are under
"Settings". The app does not hide, and this does not protect you from a ban.

## Privacy

No account, no ads, no tracking. The [privacy policy](PRIVACY.md) says what the app sends, to whom, and how to turn it off.

## Code signing

The downloads are not signed, so Windows may warn you when you open the installer. The SHA-256 checksums are on the
[download page](https://github.com/works-on-my-toaster/TFD-Assistant/releases), so you can check that your file is the original.

## License

[GPL-3.0](LICENSE). The app ships with Piper and eSpeak NG (GPL-3.0), Kokoro-ONNX, pywebview, ONNX Runtime and SentencePiece, among others.
The chat's language model is [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT). It is not included; the app downloads it from there when you press the button. The other
licenses are in the installed app under `_internal\lizenzen`. Game data and pictures belong to Nexon, and the app loads them directly from there.

Data based on NEXON Open API.
