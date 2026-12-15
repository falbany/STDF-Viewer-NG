# Making a release of STDF-Viewer-NG

A release is started by pushing a tag. The tag is also the version: nothing in the
repository carries a version number to bump.

1. **Merge.** Get the change onto `main` through a pull request with a green
   "Quality gates".
2. **Tag** a commit on `main` with `v` and three numbers: `git tag v4.1.0 <commit>`.
   Before that, the `[Unreleased]` entries of `CHANGELOG.md` get the version and the
   date, in a pull request of their own: the Linux package ships that file as its
   changelog.
3. **Push the tag to NG only:** `git push ng v4.1.0`
   (a tag pushed to the fork would start a release there).
4. **Watch.** `gh run list --repo falbany/STDF-Viewer-NG --workflow release.yml --limit 1`,
   then `gh run watch <id>`. If the `macos-15` leg ends "cancelled" after about a quarter
   of an hour, GitHub had no free Mac arm machine: re-run the failed jobs
   (`gh run rerun <id> --failed`; if that does not pick up the cancelled leg, re-run all
   jobs with `gh run rerun <id>`), at most three times in one sitting, and repeat later if
   it still gets none. The release is prepared only once all four PyInstaller installers are in.
   The native installers are built at the same time (NG#4). A failed one does not stop
   the release: the run then ends marked as failed, and the draft still comes, with a
   warning for each missing native installer.
5. **Look, then publish.** The run leaves a **draft** release at
   https://github.com/falbany/STDF-Viewer-NG/releases with two families of installers and
   `checksums.txt`:

   - the PyInstaller installers, the fallback: `STDF-Viewer-<tag>-64bit-macOS-arm64.dmg`,
     `-64bit-macOS-intel.dmg`, `-64bit-ubuntu.deb` and `-64bit-win10.zip`;
   - the native installers, built with Briefcase: `STDF-Viewer-<tag>-macos-arm64.dmg`,
     `-macos-x86_64.dmg`, `-windows-x64.msi` and `-linux-amd64.deb`.

   Until the native installers are proven, try each one before it ships: install it, launch
   the app, open a real `.stdf` file and export a workbook. The installers are not signed
   with a certificate, so the first launch needs a confirmation: on macOS *Privacy &
   Security → Open Anyway*, on Windows *SmartScreen → More info → Run anyway*. The Linux
   package is built on Ubuntu 26.04 and depends on the Python of that distribution.

   Then remove the family that is not shipped, edit the notes, and click **Publish**. A draft
   is invisible to everyone else, and the app's "Check For Updates" ignores it.

After any merge into `main`, bring the fork's `dev` level with it:

```shell
git switch dev && git pull --ff-only ng main && git push origin dev
```
