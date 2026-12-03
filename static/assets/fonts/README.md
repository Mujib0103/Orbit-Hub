# Fonts

Self-hosted so the site makes no third-party requests at runtime. All three
families are licensed under the SIL Open Font License 1.1; the full licence
text with each copyright line sits next to the files (`OFL-*.txt`). The OFL
allows use, bundling and redistribution with software; it forbids selling the
fonts on their own and reusing the reserved font names for modified versions.

Files are the Latin subset (covers Indonesian and English, including the
em dash, curly quotes and ellipsis) taken unmodified from the Fontsource
packages, version 5.3.0, downloaded on 3 December 2026 from
`cdn.jsdelivr.net/npm/<package>@5.3.0/files/`.

| File | Family / style | Package | Licence | SHA-256 |
|---|---|---|---|---|
| `inter-latin-wght-normal.woff2` | Inter, variable weight 100–900 | `@fontsource-variable/inter` | `OFL-Inter.txt` | `3100e775e8616cd2611beecfa23a4263d7037586789b43f035236a2e6fbd4c62` |
| `instrument-serif-latin-400-normal.woff2` | Instrument Serif Regular | `@fontsource/instrument-serif` | `OFL-InstrumentSerif.txt` | `5eb09b5ac0e28b67c2f041c8ba6d244604ca0c0980d65912ab2d47fed84ddc31` |
| `instrument-serif-latin-400-italic.woff2` | Instrument Serif Italic | `@fontsource/instrument-serif` | `OFL-InstrumentSerif.txt` | `5a51946dfffa82972bc98745359c46761515641fda557c25116459a9f83da4a7` |
| `jetbrains-mono-latin-400-normal.woff2` | JetBrains Mono Regular | `@fontsource/jetbrains-mono` | `OFL-JetBrainsMono.txt` | `14425ba9c695763c1547f48a206b7aa60350a33ae23de09f0407877f3fcd89eb` |

Upstream projects: Inter (github.com/rsms/inter), Instrument Serif
(github.com/Instrument/instrument-serif), JetBrains Mono
(github.com/JetBrains/JetBrainsMono).

Total about 112 KB. Only Inter and Instrument Serif Regular are preloaded.
If a file is missing the CSS falls back to system fonts (Georgia/Palatino,
system-ui/Arial with metric overrides, Consolas/ui-monospace); nothing breaks.
Do not add weights without a design reason: Instrument Serif has a single
weight by design, so headings must never be set in bold.
