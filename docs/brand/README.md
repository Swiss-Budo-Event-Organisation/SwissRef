# SwissRef brand assets

The logo of SwissRef and the files to use it. The rules for using it in the app are in the [design guideline](../../frontend/DESIGN.md#brand).

![Overview of the logo variants](overview.png)

## The mark

The _signal cross_: the referee's two scoring signals form a Swiss cross. The vertical bar is the raised arm of _ippon_ (Swiss red), the two horizontal bars the sideways arm of _waza-ari_ (referee blue). It belongs to SwissRef alone and must not be used by any other party.

The wordmark "**Swiss**Ref" is set in Inter Display Bold and Regular, the claim "SWISS REFEREES" in Inter SemiBold. All SVGs have the text converted to outlines, so they need no font.

## Colours

| Name                | Hex       | Use                                                        |
| ------------------- | --------- | ---------------------------------------------------------- |
| Swiss red           | `#DA291C` | Vertical bar of the mark; accent in the app                |
| Referee blue        | `#0A63AE` | Horizontal bars on light backgrounds; `primary` in the app |
| Referee blue (dark) | `#3D8FD9` | Horizontal bars on dark backgrounds                        |
| Ink                 | `#15191F` | Wordmark, dark backgrounds, favicon tile                   |
| Muted               | `#5B6472` | Claim on light backgrounds                                 |
| Muted (dark)        | `#B9C0CA` | Claim on dark backgrounds                                  |

## Files

| Folder                                       | Contents                                                                                                                                                                                                                                                                           |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`svg/`](svg/)                               | Vector masters: `icon`, `logo-horizontal`, `logo-stacked`, each for light backgrounds, `-on-dark`, and (icon and horizontal) `-mono-black` / `-mono-white`; `icon-tile`; `icon-maskable`, the mark on ink with room to be cropped to a circle, for the installed app               |
| [`png/`](png/)                               | Transparent PNGs: icons 64–512 px wide, logos by height (`-h100`, `-h200`, …)                                                                                                                                                                                                      |
| [`email/`](email/)                           | PNG headers for HTML e-mails, 600 px wide and @2x, light and dark, and the logo and icon @2x                                                                                                                                                                                       |
| [`frontend/public/`](../../frontend/public/) | Favicon set (`favicon.ico` 16/32/48, `favicon.svg`, `apple-touch-icon.png`, `android-chrome-*.png`, `maskable-*.png` from `icon-maskable`, `site.webmanifest`), `badge-96.png` from `icon-mono-white` for the status bar of notifications, and the e-mail images served by the app |

## Using the logo

- **Clear space:** at least half the height of the mark on every side.
- **Minimum size:** horizontal logo 120 px wide on screen; the mark alone 24 px. Below 32 px use the favicon tile (`icon-tile`), whose bars are thicker.
- **Backgrounds:** the normal version on white or light grey, the `-on-dark` version on ink or other dark colours, a mono version on photos and other colours.
- **Don't** recolour, rotate, stretch, outline or add effects to the logo, put the bars in a different order or set the wordmark in another font.

## E-mails

Most e-mail programs don't show SVG, so e-mails use the PNGs the frontend serves from `/email/`. Every e-mail has an HTML version next to the plain text; they extend [`email/base.html`](../../backend/helper/templates/email/base.html), which puts the header on top and builds its address from `settings.FRONTEND_URL`, like every link in the e-mails:

```html
<img
  src="{{ frontend_url }}/email/swissref-header@2x.png"
  width="600"
  height="112"
  alt="SwissRef – Swiss Referees"
  style="display: block; border: 0; width: 100%; max-width: 600px; height: auto"
/>
```
