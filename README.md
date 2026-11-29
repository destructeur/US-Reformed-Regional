# US-Reformed-Regional

Regional variants of **US-Reformed International**: unchanged US QWERTY,
with international characters and dead keys on **AltGr**.

<!-- BEGIN GENERATED PROFILES -->

| Locale Code | Variant | Mapping and diagram |
|---|---|---|
| `fr-CA` | French (Canada) | [Details](docs/layouts/fr-CA.md) · [Diagram](images/fr-CA.svg) |
| `fr-FR` | French (France) | [Details](docs/layouts/fr-FR.md) · [Diagram](images/fr-FR.svg) |
| `fr-BE` | French (Belgium) | [Details](docs/layouts/fr-BE.md) · [Diagram](images/fr-BE.svg) |
| `fr-CH` | French (Switzerland) | [Details](docs/layouts/fr-CH.md) · [Diagram](images/fr-CH.svg) |
| `es-ES` | Spanish (Spain) | [Details](docs/layouts/es-ES.md) · [Diagram](images/es-ES.svg) |
| `es-419` | Spanish (Latin America) | [Details](docs/layouts/es-419.md) · [Diagram](images/es-419.svg) |
| `de-DE` | German (Germany) | [Details](docs/layouts/de-DE.md) · [Diagram](images/de-DE.svg) |
| `pt-PT` | Portuguese (Portugal) | [Details](docs/layouts/pt-PT.md) · [Diagram](images/pt-PT.svg) |
| `pt-BR` | Portuguese (Brazil) | [Details](docs/layouts/pt-BR.md) · [Diagram](images/pt-BR.svg) |

<!-- END GENERATED PROFILES -->

## Usage

Use **AltGr** and **Shift+AltGr** for the characters shown on the right of
each key in the diagrams. Orange symbols are dead keys: press the shortcut,
release it, then type a letter. For example, **AltGr+'**, then **a** produces
**á**. On macOS, use **Option** as AltGr.

A dead key followed by Space produces a combining mark; followed by a
non-breaking space, it produces the spacing accent. **AltGr+Space** inserts a
non-breaking space (NBSP); **Shift+AltGr+Space** inserts a zero-width space
(ZWSP). French variants also provide a narrow non-breaking space (NNBSP) on
**AltGr+,**.

## Installation

Download and extract the archive for your locale and operating system from the
[releases page](https://github.com/destructeur/US-Reformed-Regional/releases):

| Directory | Platform | Installation |
|---|---|---|
| `installer/` | Windows x64 | Run `setup.exe` and follow the instructions. Uninstall through Installed apps. |
| `klc/` | Windows | Alternatively, open the `.klc` source in Microsoft Keyboard Layout Creator, then compile and install. |
| `ahk/` | Windows | Run with **AutoHotkey v1**, not v2, over a US base layout. |
| `pkl/` | Windows | Run `pkl.exe`. |
| `keylayout/` | macOS | Copy the `.keylayout` file to `~/Library/Keyboard Layouts/`, then select the input source in System Settings. Option acts as AltGr. |
| `xkb/` | Linux | Run `sudo sh xkb/install-system.sh`, then `sh xkb/scripts/install-xcompose.sh` **without sudo**, and select the layout. |

Create the macOS `Keyboard Layouts` folder if necessary; sign out and back in
if the input source does not appear.

## Attribution

Based on [barkloaf's US-Reformed International](https://github.com/barkloaf/US-Reformed-International),
revision [`a162094`](https://github.com/barkloaf/US-Reformed-International/tree/a16209493337573796e91953d44ab4fe7a513009).
The base layout and its copyright are preserved.
Platform exports use [KLFC 1.5.7](https://github.com/39aldo39/klfc).
Licensed under [GPL-3.0](LICENSE).
