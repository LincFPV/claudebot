# Website

The ClaudeBot website, live at [claudebot.polarisnet.xyz](https://claudebot.polarisnet.xyz): plain HTML, CSS and JavaScript in [`public/`](public), with no build step.

- **See it on your computer:** `python -m http.server -d website/public 4173`, then open http://localhost:4173.
- **Put it online:** in this folder, run `npm install`, then `npx cf auth login` once, then `npx cf deploy ./public`. The address is set in [`cloudflare.config.ts`](cloudflare.config.ts). For your own copy, change it there and in `index.html`, `robots.txt` and `sitemap.xml` in `public/`.

The pictures in `public/head` are the robot's head in 63 positions, 21 turns at three tilts. The page shows the one that faces your mouse.
