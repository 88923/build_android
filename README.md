# build_android
DO NOT COMPLAIN ABOUT IF SOMETHING IS BROKEN UNLESS YOU HAVE A FIX IN MIND, ITS JUST PUBLIC BECAUSE ITS BOTHERSOME TO SIGN IN SOMETIMES.

Reusable Android APK build system. It runs Gradle for a Gradle-based Android
project, manages the version in `version.json`, injects manifest permissions,
and can generate a GitHub Actions workflow. Use it vendored next to a project
or install it with pip.

## Requirements

- Python 3.9+
- A Gradle-based Android project (`android/` with a `gradlew` wrapper, or
  `gradle` on `PATH`)
- Java 17 and the Android SDK
- Windows 10+

If Java, the Android SDK or Gradle are missing, the build detects that from
the Gradle output and opens a small setup window. It downloads the selected
tools into `~/.build_android/tools` (no administrator rights needed), then
retries the build. Set `BUILD_ANDROID_NO_GUI=1` to use a console prompt
instead.

## Install

```
pip install git+https://github.com/88923/build_android.git
```

Or vendor this repository next to your project:

```
YourProject/
├── android/
│   ├── build.gradle
│   ├── settings.gradle
│   └── app/
└── build_android/
```

## Quick start

1. Add the Android fields to your project's `version.json`:

   ```json
   {
     "version": "1.0.0",
     "product": "MyApp",
     "company": "YourCompany",
     "android_dir": "android",
     "app_module": "app",
     "build_variant": "debug",
     "apk_name": "MyApp-debug.apk",
     "app_name": "MyApp"
   }
   ```

   If there is no `version.json`, the first run creates one with defaults.

2. Build the APK:

   ```
   python build_android/build.py build
   ```

   With a pip install, use `build-android build` (or `python -m build_android.build`).

3. The APK is copied to `dist/`.

## Usage

```
build.py [action] [--bump] [--no-bump] [--set-version X.Y.Z]
         [--product NAME] [--company NAME] [--variant VARIANT]
         [--apk-name NAME]
```

| Action | Description |
| --- | --- |
| `build` | Build the APK (default) |
| `clean` | Remove `dist/` |
| `version` | Print version info, optionally bump, then exit |
| `all` | Clean, bump version, build |
| `init-ci` | Generate `.github/workflows/build.yml` from the config |

| Option | Description |
| --- | --- |
| `--bump` | Bump the patch version |
| `--no-bump` | Do not bump the version even if auto bump is enabled |
| `--set-version X.Y.Z` | Set an explicit version |
| `--product NAME` | Override the product name |
| `--company NAME` | Override the company name |
| `--variant VARIANT` | Android build variant (`debug` or `release`) |
| `--apk-name NAME` | Override the output APK filename |

## Configuration

Fields in `version.json`:

| Field | Default | Description |
| --- | --- | --- |
| `android_dir` | `android` | Path to the Gradle project |
| `app_module` | `app` | Gradle app module |
| `build_variant` | `debug` | `debug` or `release` |
| `apk_name` | `App-debug.apk` | Output APK filename |
| `app_name` | `App` | App name shown in the build banner |
| `application_id` | `com.example.app` | Android applicationId |
| `min_sdk` | `24` | Minimum SDK version |
| `target_sdk` | `34` | Target SDK version |
| `compile_sdk` | `34` | Compile SDK version |
| `permissions` | `[]` | Permissions injected into `AndroidManifest.xml` |
| `github_actions` | none | Settings for the generated CI workflow |

`permissions` entries can be plain strings or objects with extra attributes:

```json
"permissions": [
  "android.permission.CAMERA",
  {"name": "android.permission.WRITE_EXTERNAL_STORAGE", "maxSdkVersion": "28"}
]
```

Existing permissions in the manifest are kept. See [USAGE.txt](USAGE.txt) for
the full reference, including the `github_actions` options and
`sdk_packages`.

## Tool setup window

When a build fails because a system tool is missing, for example:

```
ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH.
```

a window lists the missing tools (Java JDK, Android SDK, Gradle). Click
**Install** to download them into `~/.build_android/tools`, then **Continue**
to retry the build. Tools installed there are picked up automatically by
later builds. The window can also be opened directly:

```
python -m build_android.utils.setup_gui
```

## Repository layout

```
build.py            CLI entry point
android/            Gradle build, config loading, manifest patching, CI workflow
storage/            version.json handling
utils/              paths, bootstrap, app info, tool setup (prereqs, setup_gui)
tests/              unit tests
USAGE.txt           full reference
```

## Tests

```
python -m unittest discover -s tests
```

## License

Source-available; see [LICENSE](LICENSE). You may use and modify the tool and
build your own apps with it, but you may not sell or redistribute the tool
itself. Apps built with it are yours to license and sell however you like.

## Issues

Report bugs or request features at
https://github.com/88923/build_android/issues.
