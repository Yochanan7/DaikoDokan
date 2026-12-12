import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Flutter also builds generated test listeners as APKs. They must never
// replace the installed checkout app, even when run on the same device.
val targetPath = providers.gradleProperty("target").orElse("lib/main.dart").get()
val testRunner = !file(targetPath).toPath().endsWith("lib/main.dart")
val releaseKeys = rootProject.file("key.properties")

android {
    namespace = "com.yochanan7.daiko_scanner"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.yochanan7.daiko_scanner"
        if (testRunner) applicationIdSuffix = ".integration"
        manifestPlaceholders["applicationLabel"] =
            if (testRunner) "Daiko Dokan Tests" else "Daiko Dokan"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildTypes.getByName("release").proguardFiles("proguard-rules.pro")

    // An unsigned release can be built for CI. Never distribute with debug keys.
    if (releaseKeys.isFile) {
        val keys = Properties().apply { releaseKeys.inputStream().use { load(it) } }
        val releaseSigning = signingConfigs.create("release") {
            storeFile = rootProject.file(keys.getProperty("storeFile"))
            storePassword = keys.getProperty("storePassword")
            keyAlias = keys.getProperty("keyAlias")
            keyPassword = keys.getProperty("keyPassword")
        }
        buildTypes.getByName("release").signingConfig = releaseSigning
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

dependencies {
    implementation("com.google.mlkit:text-recognition-devanagari:16.0.1")
}
