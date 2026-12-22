# Fonts

Self-hosted (no request to a third party at runtime), latin subset, copied from the Arrakis
IT Services design system. Both families are licensed under the SIL Open Font License 1.1
(https://openfontlicense.org):

| Files | Family | Weights | Use | Copyright |
|---|---|---|---|---|
| `inter-latin-{400,500,600,700}-normal.woff2` | Inter | 400, 500, 600, 700 | text | The Inter Project Authors |
| `lexend-latin-{500,600,700}-normal.woff2` | Lexend | 500, 600, 700 | headings | The Lexend Project Authors |

Monospaced text (audit details) uses the system monospace font: nothing is downloaded.
The PDF export embeds the same files (WeasyPrint resolves `fonts/…` against `app/static`).
