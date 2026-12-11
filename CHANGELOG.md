# Changes

Every release gets a short list of what changed. The build workflow copies the
section that matches the tag into the release page on GitHub.

## 1.1.4

- The settings cards have room above the title, so a title no longer sits on the
  card border.

## 1.1.3

- The corner widget could stay inside a Windows wallpaper layer. There it took
  no clicks and no drags. It now leaves that layer on every layout change.
- Task colours get brighter on a dark wallpaper, like the accent. The hue you
  picked stays the same.
- Settings uses a column of bubbles on the left, one scrollable page at a time,
  and a link back to the main page.

## 1.1.2

- The accent gets brighter when the text switches to light, so the date line and
  today's outline stay clear on a dark wallpaper.

## 1.1.1

- The text colour is read from the wallpaper: light text on a dark one, dark text
  on a light one. A colour you pick yourself takes over.
- Leaving the full wallpaper layout to the corner layout no longer hides the
  calendar.
- The corner widget no longer floats above other windows at start-up.

## 1.1.0

- New paper-and-ink look that matches the website.
- Google sign-in cards, a cleaner tray menu and a clear day window.
- Releases are built and published by GitHub Actions when a `v*` tag is pushed.
