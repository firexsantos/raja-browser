plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.rajabrowser.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.rajabrowser.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    // Kunci rilis permanen: dibaca dari variabel lingkungan (CI: GitHub secrets). Tidak pernah ada di repo.
    // APK update harus ditandatangani kunci yang SAMA, kalau tidak Android menolak memasangnya.
    val ks = System.getenv("RAJA_KEYSTORE")
    signingConfigs {
        if (ks != null) create("release") {
            storeFile = file(ks)
            storePassword = System.getenv("RAJA_KEYSTORE_PASSWORD")
            keyAlias = System.getenv("RAJA_KEY_ALIAS") ?: "raja"
            keyPassword = System.getenv("RAJA_KEY_PASSWORD") ?: System.getenv("RAJA_KEYSTORE_PASSWORD")
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"          // bisa terpasang berdampingan dengan versi rilis
        }
        release {
            if (ks != null) signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { viewBinding = true; buildConfig = true }
    testOptions {
        unitTests.all { t ->
            listOf("RAJA_SYNC_URL", "RAJA_PY").forEach { k -> System.getenv(k)?.let { t.environment(k, it) } }
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.1.0")
    implementation("androidx.recyclerview:recyclerview:1.3.2")
    implementation("androidx.biometric:biometric:1.1.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")   // org.json asli (di unit test JVM, versi Android hanya stub)
}
