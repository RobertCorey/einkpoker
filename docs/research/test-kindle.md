# The jailbroken test Kindle (measured 2026-12-20)

A Kindle **Paperwhite 5** (firmware 5.19.2, jailbroken, KOReader installed) on the home Wi-Fi (address in `$KINDLE_HOST`). Not rob's everyday reading Kindle. Only reachable from the Pi, so device checks are a local step, not CI.

## What its browser reports
| | Test Kindle (PW5) | rob's reading Kindle (from portal analytics) |
|---|---|---|
| Viewport (innerWidth x innerHeight) | **618 x 716** | 636 x 740 |
| screen | 618 x 824 | 636 x 848 |
| devicePixelRatio | 2 | 2 |
| 22px serif alphabet width | 322 px | 322 px |
| 22px monospace alphabet | 378 px | 378 px |

So fonts render identically; only the size differs. **Design for both: 618 wide minimum, 716 tall minimum (budget ~696 with 20 px slack).**

- Engine: **Chromium 80.0.3987.149** (`/usr/bin/chromium/bin/kindle_browser`, a content_shell build, run by `/usr/bin/browser` with `--force-device-scale-factor=2 --js-flags=--jitless --single-process --enable-low-end-device-mode --enable-grayscale-mode`, window placed at y=215 device px under the browser bar). The HTTP User-Agent header is the spoofed `... AppleWebKit/531.2+ ... Kindle/3.0+`; `navigator.userAgent` in JS ends `Chrome/80.0.3987.149 Mobile Safari/537.36`.
- Features: no touch events (`ontouchstart` absent), **pointer events present**, hover: hover, pointer: fine (taps arrive as mouse/pointer events). WebSocket, EventSource and serviceWorker objects exist (not yet tested end to end). `prefers-color-scheme: dark` is false, `(color)` matches despite grayscale. JIT is off, so JS is slow: keep scripts tiny.
- Only http(s) URLs load; `file://` shows an "Invalid Protocol" system dialog.
- Remote debugging: `--remote-debugging-port` is accepted but no port opens (probably compiled out). So no CDP on the device.

## Driving it from the Pi
- SSH: KOReader's SSH plugin (port 2222, Pi key in `/mnt/us/koreader/settings/SSH/authorized_keys`). A second dropbear on **port 2223** started from `/mnt/us/koreader` survives KOReader exiting, until reboot: `cd /mnt/us/koreader && ./dropbear -E -R -p2223 -P /tmp/dropbear_pi.pid` plus an iptables ACCEPT for 2223.
- Keep it awake: `lipc-set-prop com.lab126.powerd preventScreenSaver 1`.
- Open a page: `lipc-set-prop com.lab126.browser loadURL "http://..."` (browser already open), or `lipc-set-prop com.lab126.appmgrd start "app://com.lab126.browser?view=URL"` to start it.
- Serve a dev server to it without opening the Pi's firewall: run the server on Pi 127.0.0.1:PORT and `ssh -N -p 2223 -R PORT:127.0.0.1:PORT root@$KINDLE_HOST`; the Kindle loads `http://127.0.0.1:PORT/`.
- Get numbers back: the page sends `new Image().src="/r?..."`; read the server's access log.
- `tools/kshot out.png [--half]`: screenshot from /dev/fb0. `tools/ktap X Y`: tap at screen pixels (multitouch protocol B on /dev/input/event1; touch coordinates = screen pixels on a PW5). CSS px = screen px / 2, and the page starts at screen y = 215.
- KOReader draws straight to the framebuffer, so exit it before testing the browser.

## What broke it (2026-12-21 and 2026-12-25)
The Kindle's X server crashed three times, and its screen stayed frozen or blank until a restart. Each time `tools/ktap`
had been used since the last restart: about 12 hours before, about 19 hours before, and 3 seconds before, in a test of
327 taps. `ktap` sent the clock's lower 16 bits as the touch's tracking ID. Amazon's X input driver (`multitouch.so`)
uses that ID as the place in lists of 16 and doesn't check it (seen in the driver itself), so a larger one writes into
other memory of the X server, which crashes when it next uses that. A real finger's ID is its slot: 0 for the first.
[kindle-devkit](https://github.com/rorar/kindle-devkit) found the same on a Paperwhite 4. No backtrace was left, so this
is very likely, not proven. So:
- `ktap` sends ID 0. Whatever else writes touch events must keep the ID within 0-15 (-1 when the finger lifts).
- After a crash X starts again by itself, but the home screen and browser may not: hold the power button to restart.
  After a restart, SSH is closed until KOReader's SSH server is turned on.
- X is version 1.8.2 with Amazon's own drivers; its log is in memory and gone after a restart, so copy
  `/var/log/Xorg.0.log.old` and `/var/log/messages` first.
