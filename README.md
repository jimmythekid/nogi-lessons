# No-Gi Lessons

Lesson plans and curriculum for Monday/Wednesday AM no-gi judo and no-gi BJJ classes.

The source is the Logseq graph (`~/Documents/logseq_graphs`): every page whose name starts with `No-Gi`. `build.py` turns those pages into a static site in `docs/`, which GitHub Pages serves. Every page has a `noindex` tag and `robots.txt` blocks crawlers, so the site is unlisted.

To publish after editing in Logseq:

```sh
./publish.sh
```

## Password protection

Every page is encrypted with StatiCrypt during the build. The password lives outside the repo, in `~/.config/nogi-lessons/site-password`. If that file is missing, the build stops rather than publishing an unprotected site. To change the password, edit that file and run `./publish.sh`. Visitors who chose "remember me" will need to enter the new one. Images and the PDF in `docs/assets/` are not encrypted.
