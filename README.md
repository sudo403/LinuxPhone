# LinuxPhone · Native Linux on the Google Pixel 6

LinuxPhone is an experimental port of Nura / postmarketOS to the Google Pixel 6 (`oriole`, Google Tensor GS101). The first goal is to boot a minimal Linux system from RAM and confirm that its first userspace process, PID 1, runs on the phone. The longer-term goal is a live Phosh desktop that leaves internal storage untouched.

> **NI-03.6 Connectivity & Installation Research.** Предыдущие физические испытания подтвердили RAM Linux, экран/touch, Phosh, Firefox, Mali/Panfrost и управление тремя CPUFreq policy. Новый NI-03.6 ещё не испытывался на Pixel: первым отдельным запуском должен быть Power Probe. Постоянная установка не готова.

Новая версия: [отчёт NI-03.6](oriole-safe-a2/lab/interactive/ni036/REPORT-036.md), [первое испытание](oriole-safe-a2/lab/interactive/ni036/FIRST_TRIAL.md), [USB-сеть](oriole-safe-a2/lab/interactive/ni036/USB_NETWORKING.md). Независимое [исследование постоянной установки](research/permanent-installation/INSTALLATION_FEASIBILITY.md) и [HTML](research/permanent-installation/index.html) отделяют реальные виртуальные проверки от недоказанной готовности UFS/Pixel.

**Do not use this repository as an installation guide for your daily phone.** Historical scripts can erase data. You can run the checks below without connecting a phone, unlocking its bootloader or flashing partitions.

## Where to start

| Question | Read first |
| --- | --- |
| What happened during the boot attempt? | [Restart timing](oriole-safe-a2/lab/timer7/REPORT.md) and [USB and display diagnostics](oriole-safe-a2/lab/timer7/NEXT_DIAGNOSTICS.md) |
| How does the RAM boot work? | [Minimal probe without UFS](oriole-safe-a2/lab/first/README.md) and [Phosh live environment](oriole-safe-a2/LIVE.md) |
| Which hardware works? | [Hardware support](oriole-safe-a2/HARDWARE_SUPPORT.md) and [remaining blockers](oriole-safe-a2/REMAINING_BLOCKERS.md) |
| How was the build tested? | [Lab setup](oriole-safe-a2/LAB_BUILD.md) and [build results](oriole-safe-a2/BUILD_RESULT.md) |
| What can go wrong? | [Initial audit](AUDIT_REPORT.md), [risk assessment](RISK_REPORT.md), [recovery plan](RECOVERY_PLAN.md) and [slot B analysis](outputs/oriole-slot-b/SLOT_B_PLAN.md) |

Most lab reports are in Russian. Some upstream documentation is in German. The root audit describes the initial assessment. For later experiments, start with the reports in [lab](oriole-safe-a2/lab/).

## Run the local checks

Use a Linux host with Git, Python 3, the Python packages `cryptography` and `pyelftools`, a C compiler, GNU cpio and OpenSSL. See the [build notes](oriole-safe-a2/BUILD_INSTRUCTIONS.md) for the tested environment and additional tools.

```sh
git clone https://github.com/sudo403/LinuxPhone.git
cd LinuxPhone
sha256sum -c reports.sha256
cd oriole-safe-a2
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s components/oriole-fingerprint/tests -v
```

The default suite skips two integration checks. To enable the file-backed LUKS test, install cryptsetup and set `ORIOLE_TEST_LUKS=1`. To test package assembly, set `ORIOLE_FACTORY` to the absolute path of the official A2 factory ZIP. Run the main suite again with those variables exported.

## Repository layout

- [oriole-safe-a2](oriole-safe-a2/) contains the [safety checks](oriole-safe-a2/safe/), [lab builds](oriole-safe-a2/lab/), [device components](oriole-safe-a2/components/) and [tests](oriole-safe-a2/tests/).
- [oriole_avb_check.py](oriole_avb_check.py) checks image structure and the factory archive checksum offline. It cannot establish whether the bootloader will trust an image.
- [evidence](evidence/) and [work](work/) contain audit scripts. Some use paths from the original lab machine. Device logs, private keys, factory archives and generated images stay outside Git. Some reports refer to these local files.
- [External source trees](.gitmodules) are pinned as Git submodules. From the repository root, run `git submodule update --init linux-gs101` for the kernel alone or `git submodule update --init` for all top-level dependencies. Check [sources.lock](oriole-safe-a2/sources.lock) and [archives.lock](oriole-safe-a2/archives.lock) for the inputs required by a specific build.

## Commit messages and automatic pushes

Describe **what changed and why** in each commit. Include verification results in the body when relevant. GitHub displays this message alongside the diff.

In a fresh clone with write access, review the [post-commit hook](.githooks/post-commit) and enable it once from the repository root. The SSH remote requires a key authorized for this repository.

```sh
git remote set-url origin git@github.com:sudo403/LinuxPhone.git
git config --local core.hooksPath .githooks
```

For example, after editing the test instructions:

```sh
git add README.md
git diff --cached
git commit -m "Document test dependencies so contributors can run checks on a clean host"
```

Each commit pushes the current branch to the same branch name on `origin`. The hook skips detached HEAD and does not push submodule commits. If a push fails, the commit remains local. Resolve the error and retry with `git push origin HEAD`. To disable the hook, run `git config --local --unset core.hooksPath`.

## Credits and licensing

LinuxPhone builds on the [unofficial Pixel 6 Nura port](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). See the [source list](SOURCES.md), [license texts](oriole-safe-a2/LICENSES/) and individual component notices.
