#!/bin/sh
# Flutter reuses app-debug.apk for integration tests. Keep the installable
# demo in a separate directory and check the application ID before publishing.
set -eu
cd "$(dirname "$0")/.."
flutter build apk --debug --target lib/main.dart --dart-define="DAIKO_ORIGIN=${DAIKO_ORIGIN:-}"
if ! grep -Eq '"applicationId"[[:space:]]*:[[:space:]]*"com\.yochanan7\.daiko_scanner"' build/app/outputs/apk/debug/output-metadata.json
then
    echo "Unexpected Android application ID. Refusing to copy this APK." >&2
    exit 1
fi
mkdir -p build/verified
cp build/app/outputs/flutter-apk/app-debug.apk build/verified/daiko-dokan-debug.apk
echo "Ready for local development at build/verified/daiko-dokan-debug.apk"
