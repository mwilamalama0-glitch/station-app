STATION APP (trial version) - Android
=====================================

What it is
  A small Android app that opens your Station system full screen. It does not hold any data of its own:
  everything (trips, seats, tickets, sales) stays on your Station server, so the app and the website always agree.
  The server address is typed in the first time the app opens and can be changed any time
  (three dots menu > Change server address). Nothing needs rebuilding when the server address changes later.

  It also lets the phone use GPS (bus tracking, nearest station) and the camera (scanning tickets at the gate).

What you need
  - The https address of the Station system on the internet (for example your Cloudflare address).
    A LAN address (http://192.168...) also works, but only on the same Wi-Fi.
  - A computer with Android Studio (free) to build the app once.

EASIEST WAY: get the APK file without installing anything (free GitHub account needed)
  1. Sign in at github.com and press New repository. Name it station-app (Private is fine) and create it.
  2. Press "uploading an existing file" and drag in EVERYTHING inside the unzipped StationApp folder
     (including the hidden folder .github). Press Commit changes.
  3. Open the Actions tab and wait about 5 minutes for "Build Station app" to show a green tick.
  4. Open that run, scroll to Artifacts, download "Station-app-apk". Unzip it: app-debug.apk is the app.
  5. Follow "Install on a phone" below.

ANOTHER WAY (no coding at all, needs the https address): go to pwabuilder.com, type the Station address, press Start,
  then Package for stores > Android > Generate. It gives a zip with an APK to install. (Station is already set up for it.)

Build it yourself instead (one time, about 15 minutes)
  1. Install Android Studio from developer.android.com/studio.
  2. Unzip this folder. In Android Studio choose File > Open and select the folder "StationApp".
  3. Wait for "Gradle sync" to finish (it downloads what it needs; the first time takes a few minutes).
  4. Choose Build > Build Bundle(s) / APK(s) > Build APK(s).
  5. When it says "APK(s) generated successfully" press "locate". The file is app-debug.apk.

Install on a phone
  1. Send app-debug.apk to the phone (WhatsApp, email, USB cable or Google Drive).
  2. Open it on the phone. If asked, allow "Install unknown apps" for the app you opened it from.
  3. Open "Station". Type the Station address (for example https://station.yourcompany.com) and press Save.
  4. Allow Location and Camera when asked.

Changing the server later (when the trial ends)
  Three dots menu > Change server address > type the new address > Save. Nothing else changes.

Before putting it on the Google Play Store (later)
  - Make a release build signed with your own key (Build > Generate Signed Bundle / APK).
  - Change the icon and the name if you want (app/src/main/res and strings.xml).
  - Google Play charges a once-only developer fee of 25 US dollars.

iPhone
  iPhone users do not need an app file: open the Station address in Safari, press Share, then "Add to Home Screen".
  A store version for Apple needs a Mac and an Apple developer account (99 US dollars a year) and can be added later.

Notes
  - This trial app was written but could not be compiled on the machine that prepared it, so the first
    build is also its first test. If Android Studio shows an error, send the message and it will be fixed.
