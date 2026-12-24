[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Stacks

Desktop files grouped into stacks, and Dock folders that open as a fan, a grid or a list.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Pilhas**).

![Stacks](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pilhas-mesa.webp)

## What it does

- Right-click the desktop ▸ Use Stacks (or ⌃⌘0); Group Stacks By kind, dates or tags
- Click a stack to expand it in place, click again to collapse; scrub with two fingers to flip through thumbnails
- New screenshots join the "Screenshots" stack automatically
- Downloads in the Dock as a Fan, Grid or List, with Sort By, Display as Folder or Stack, and Show in Celeiro
- Drag an item from a stack into another app, or drop files on the icon to move them into the folder

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌃⌘0 | use stacks |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

