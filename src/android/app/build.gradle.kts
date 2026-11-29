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

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin {
        compilerOptions {
            jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
        }
    }
}

dependencies {
    implementation("com.google.zxing:core:3.5.3")
    testImplementation("junit:junit:4.13.2")
}

tasks.withType<Test>().configureEach {
    // Un único fichero de vectores valida el protocolo en Python y en Kotlin.
    workingDir = rootDir
    systemProperty("protocol.vectors", rootProject.file("../common/protocol_vectors.jsonl").absolutePath)
}
