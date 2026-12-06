plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Prototipe Raja Browser di atas GeckoView (mesin Firefox dari Mozilla).
// Tujuan: membuktikan login Google berfungsi sebelum aplikasi utama dipindah dari Android WebView.
android {
    namespace = "com.rajabrowser.gecko"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.rajabrowser.gecko"      // terpasang berdampingan dengan Raja Browser biasa
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1-gecko"
        ndk { abiFilters += listOf("arm64-v8a") }     // hampir semua HP Android 2019+; APK jauh lebih kecil
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")   // prototipe: cukup kunci debug, paket terpisah
        }
    }
    packaging { jniLibs { useLegacyPackaging = true } }      // pustaka native dikompres di APK
    lint { checkReleaseBuilds = false }                     // lint AGP 8.7 crash pada pustaka lifecycle baru
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("org.mozilla.geckoview:geckoview:140.0.20250707120347")
    implementation("androidx.appcompat:appcompat:1.7.0")
}
