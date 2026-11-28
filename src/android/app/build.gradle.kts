plugins {
    id("com.android.application")
    kotlin("android")
}

android {
    namespace = "org.easycontrol"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.easycontrol"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

tasks.withType<Test>().configureEach {
    // Un único fichero de vectores valida el protocolo en Python y en Kotlin.
    workingDir = rootDir
    systemProperty("protocol.vectors", rootProject.file("../common/protocol_vectors.jsonl").absolutePath)
}
