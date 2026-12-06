// Mirror Maven Central milik Google didahulukan: Maven Central sering membalas 429 di CI.
pluginManagement {
    repositories { google(); maven("https://maven-central.storage-download.googleapis.com/maven2/"); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google(); maven("https://maven-central.storage-download.googleapis.com/maven2/"); mavenCentral()
        // GeckoView (mesin Firefox) untuk prototipe :gecko
        maven("https://maven.mozilla.org/maven2/") { content { includeGroupByRegex("org\\.mozilla.*") } }
    }
}
rootProject.name = "Raja Browser"
include(":app")
include(":gecko")      // prototipe GeckoView (mesin Firefox) — uji login Google
