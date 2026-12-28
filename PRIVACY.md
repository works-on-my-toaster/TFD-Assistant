# Privacy policy

[Deutsch](PRIVACY.de.md)

As of December 28, 2026. This applies to TFD Assistant, the installed Windows app. The Linux version and the app started from source
never contact the app's server: for them, only the section "Other services" applies.

## In short

- No account, no name, no ads, no tracking.
- The app's server counts how many people have the app open. You can turn that off during installation and later in the settings.
- Your runs are only sent if you turn on "Share runs" yourself. It is off at first.
- Screenshots, videos, voices and your questions in the chat stay on your PC.

## Who is responsible

- Name: Rami Ghanim
- Address: Friedrichstr. 46, 76646 Bruchsal, Germany
- Email: haku0x@hostnest.de

## Counting users ("Users online")

While the app is open, it checks in with the app's server once a minute, encrypted, with a random number. If the app was closed for
more than three minutes, it gets a new number. The server keeps the number and your IP address only in memory, to count and to limit
abuse, drops them a few minutes after the last check-in and does not write them down. Only the total is shown.

Turn it off: untick "Count me as a user" during installation, or later choose "Off" under "Settings", "Count me as a user".

## Sharing runs (voluntary)

Only if you turn on "Share runs" under "Settings", the app sends your runs and damage values to its server, encrypted.

- Included: date, Descendant, weapon type, playstyle, game mode, cards, loadout, result, duration, damage, the app's version and a
  random number that belongs to your installation.
- Not included: your name, your game account, times of day, images and videos.
- Purpose: statistics and better tips.
- Stored: until you delete it. "Delete shared runs" under "Settings" removes everything from the server and turns sharing off.
  The server's own backup copy follows within about an hour.
- For the current day, the server also remembers in memory how many entries came from an IP address, to limit abuse.

If you remove the app, delete your shared runs first. Afterwards nobody knows which ones were yours.

## Updates

The installed app asks the app's server for a new version at startup and every four hours, and downloads it from there. It sends
nothing about you. As with any internet connection, the server sees your IP address. It does not write it down. Updates are signed,
and the app refuses any that were changed.

## Where the server is

The server is rented from SpexHosting (Felix Oldenbürger, Hamburg, Germany, https://spexhosting.de). According to the provider, its servers
are in Frankfurt am Main, Germany. The provider passes the connections on and may process IP addresses while doing so, for example to
protect against attacks.

## Other services

The app loads some things directly from others. They see your IP address, and their own privacy policies apply:

- Nexon (open.api.nexon.com and the image addresses named there): game data and pictures, at startup.
- Hugging Face (huggingface.co): the language model for the chat and some voices, only after you ask for them.
- GitHub (github.com): other voices, only after you ask for them.
- Microsoft: only if Edge WebView2 is missing and you agree to download it during installation.
- Links to builds, videos and sources open in your browser.

## On your PC

Settings, runs, recordings and backups are in `%LOCALAPPDATA%\TFD Assistant`. Recordings show the game window, including its chat.
Nothing of this is sent, except runs you share. When you remove the app, the uninstaller asks whether to delete this data too.

## Your rights

The legal basis for sharing is your consent (Art. 6(1)(a) GDPR), which you can withdraw at any time by turning it off. For counting and
updates, it is the legitimate interest in knowing the number of users and keeping the app current and secure (Art. 6(1)(f) GDPR).

You have the right to access, rectification, erasure, restriction, data portability and objection, and you can complain to a data
protection authority. Because the server knows no names, shared runs can only be matched and deleted through the app itself.

## Questions

Write to the email address above. You can also report bugs and ideas at https://github.com/works-on-my-toaster/TFD-Assistant/issues. Issues are public, so don't put anything private in them.
