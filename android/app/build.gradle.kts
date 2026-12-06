import org.gradle.api.tasks.Exec

plugins {
    id("com.android.application")
}

val pennyVersion = providers.gradleProperty("pennyVersion").orElse("1.0.0").get()
val pennyVersionCode = providers.gradleProperty("pennyVersionCode").orElse("1").get().toInt()
val webAssetsDir = layout.buildDirectory.dir("generated/pennyWebAssets")
val releaseStore = providers.environmentVariable("PENNY_ANDROID_KEYSTORE").orNull
val releaseSigningValues = mapOf(
    "PENNY_ANDROID_KEYSTORE" to releaseStore,
    "PENNY_ANDROID_STORE_PASSWORD" to
        providers.environmentVariable("PENNY_ANDROID_STORE_PASSWORD").orNull,
    "PENNY_ANDROID_KEY_ALIAS" to
        providers.environmentVariable("PENNY_ANDROID_KEY_ALIAS").orNull,
    "PENNY_ANDROID_KEY_PASSWORD" to
        providers.environmentVariable("PENNY_ANDROID_KEY_PASSWORD").orNull,
)
if (releaseSigningValues.values.any { it != null } &&
    releaseSigningValues.values.any { it == null }) {
    val missing = releaseSigningValues.filterValues { it == null }.keys
    throw GradleException("Firma Android incompleta: mancano ${missing.joinToString()}")
}

val syncWebAssets = tasks.register<Exec>("syncWebAssets") {
    val source = rootProject.file("../docs")
    val script = rootProject.file("../tools/sync_android_assets.py")
    val python = providers.environmentVariable("PYTHON").orElse("python3").get()
    inputs.dir(source)
    inputs.file(script)
    outputs.dir(webAssetsDir)
    commandLine(
        python,
        script.absolutePath,
        "--source",
        source.absolutePath,
        "--output",
        webAssetsDir.get().asFile.absolutePath,
    )
}

android {
    namespace = "com.pennyandfriends.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.pennyandfriends.app"
        minSdk = 24
        targetSdk = 35
        versionCode = pennyVersionCode
        versionName = pennyVersion
        buildConfigField(
            "String",
            "WEB_ENTRY_URL",
            "\"https://appassets.androidplatform.net/assets/penny/index.html\"",
        )
    }

    buildFeatures {
        buildConfig = true
    }

    sourceSets {
        named("main") {
            assets.srcDir(webAssetsDir)
        }
    }

    signingConfigs {
        if (releaseStore != null) {
            create("release") {
                storeFile = file(releaseStore)
                storePassword = releaseSigningValues["PENNY_ANDROID_STORE_PASSWORD"]
                keyAlias = releaseSigningValues["PENNY_ANDROID_KEY_ALIAS"]
                keyPassword = releaseSigningValues["PENNY_ANDROID_KEY_PASSWORD"]
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
            isDebuggable = true
        }
        release {
            isMinifyEnabled = false
            isShrinkResources = false
            if (releaseStore != null) {
                signingConfig = signingConfigs.getByName("release")
            }
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging {
        resources {
            excludes += setOf("META-INF/AL2.0", "META-INF/LGPL2.1", "META-INF/DEPENDENCIES")
        }
    }
}

tasks.named("preBuild") {
    dependsOn(syncWebAssets)
}

configurations.configureEach {
    resolutionStrategy {
        // Niente versioni dinamiche o snapshot mutevoli: la release deve
        // risolvere gli stessi artefatti a parità di file di build.
        failOnNonReproducibleResolution()
        eachDependency {
            if (requested.version?.contains("+") == true) {
                throw GradleException("Versione dinamica non ammessa: $requested")
            }
        }
    }
}

dependencies {
    // WebViewAssetLoader: serve la demo locale da un'origine HTTPS fittizia,
    // senza aprire file:// e senza alcun permesso di rete.
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("androidx.core:core:1.15.0")
}