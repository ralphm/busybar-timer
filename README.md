# Busy Bar Timer App

A countdown timer for the BUSY Bar, for running quiz rounds and other short timed activities. It runs on the bar itself.

![a countdown on the bar: the white rendering, the red last seconds, and the finish](docs/countdown.gif)

## Controls

| Control      | Ready             | Running         | Paused          | Finished                 |
| ------------ | ----------------- | --------------- | --------------- | ------------------------ |
| Main button  | start             | pause           | resume          | start a full countdown   |
| Encoder      | set the duration  | —               | —               | —                        |
| Back         | leave the app     | back to the top | back to the top | back to the top          |

The last seconds of a countdown flash red, with ticks and a blink of the status LED, as the bar's own timer does. At zero the finish cue plays and the app returns to its start screen — or the main button starts a fresh countdown straight away. Pausing lays the hourglass on its side until you resume.

Long countdowns can announce their final stretches: with the warning and critical settings on, the time turns amber through the last warning seconds and red through the last critical seconds — 5-second steps, mirroring the duration — but only when the countdown started beyond those marks, so a session that began inside one never changes colour. Entering a stage blinks the status LED in its colour once, and a pause keeps the stage's colour until you resume.

## Installing

The app is built from source. Node 24 (see `.nvmrc`) and pnpm are required.

```sh
pnpm install
pnpm build --tgz                  # the package, in dist/
pnpm app:install --addr <host>    # omit --addr over USB
```

Once installed, launch it from the bar's apps menu. To remove it again, run `pnpm app:uninstall --addr <host>`. The bar must run firmware that includes the JavaScript app platform; the design notes explain that requirement.

## Settings

The app has a settings screen with four fields: `duration` — the countdown length, 5 seconds to 59:55 in 5-second steps —, `warning_seconds` and `critical_seconds` — the last seconds of a long countdown, shown in amber and then red when the session started beyond those marks, also in 5-second steps and each off at 0 —, and `sound`, which turns the ticking and finish cues off and on again. These values are stored on the device and survive a restart. The encoder on the start screen nudges the duration for the current session; a running JS app can only read its own settings, so that on-the-fly change is not written back and the next launch returns to the duration set on the Settings screen.

## License

MIT for everything (see `LICENSE`) except the two files in `src/sounds/`, which are CC-BY-SA-4.0 (© Flipper FZCO, from the BUSY Bar firmware); their attribution and license text are in `ATTRIBUTION.md` and `LICENSES/CC-BY-SA-4.0.txt`.

How the app works — the device model it lives in, the timer's choices, and how the artwork is made — is written down in [DESIGN.md](DESIGN.md).
