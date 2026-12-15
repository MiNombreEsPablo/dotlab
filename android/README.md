# Dotlab for Android

A Trusted Web Activity: a small Android app that opens https://dotlab.bugueno.co/ in Chrome without the browser's
bar. It holds no copy of the app; every visit runs the website, so web changes reach it with no new APK. Only
`twa-manifest.json` is kept in git; everything else here is generated from it by
[Bubblewrap](https://github.com/GoogleChromeLabs/bubblewrap) and ignored.

**The signing key** is `~/.android-keys/dotlab.keystore` (alias `dotlab`), its password in `~/.android-keys/dotlab.env`.
Neither is in git. Back both up: an app can only be updated with the key it was first signed with.

## Build

```bash
npm i -g @bubblewrap/cli                       # first run downloads JDK 17 and the Android SDK into ~/.bubblewrap
cd android
bubblewrap update --skipVersionUpgrade         # regenerate the Gradle project from twa-manifest.json (after a clone)
set -a; . ~/.android-keys/dotlab.env; set +a   # passwords for the build
bubblewrap build --skipPwaValidation           # app-release-signed.apk (sideload) and app-release-bundle.aab (Play)
adb install -r app-release-signed.apk
```

For a new release raise `appVersionCode` (and `appVersionName`) in `twa-manifest.json`.

## Release

The site's About box and the README link to `releases/latest/download/dotlab.apk`, so the APK must be attached to
the newest GitHub release under exactly that name:

```bash
cp app-release-signed.apk dotlab.apk
gh release create android-v1.0.0 dotlab.apk --title "Android app 1.0.0" --notes "..."
```

GitHub's "latest" is the newest release of any kind: if the repo ever publishes another release, attach `dotlab.apk`
to it too, or the download link breaks.

A new APK is needed only when `twa-manifest.json` changes (name, icon, colours); web changes reach the app on their own.

## The browser bar

Android hides the bar only if `https://dotlab.bugueno.co/.well-known/assetlinks.json` (source:
`src/dotlab/web/.well-known/assetlinks.json`) names this package and the SHA-256 of the key that signed the installed
app. `tests/test_web_site.py` checks it matches `fingerprints` here. On Google Play, Google re-signs the app with its own
key: add that key's SHA-256 (Play Console → Test and release → App integrity) to both files.

**Before a Play release:** Help → About links to Ko-fi. Google Play has rejected apps for donation links that bypass
its billing, so hide that link inside the Play app (or remove it there) before submitting.
