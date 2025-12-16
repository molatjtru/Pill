[app]
title = 복약 도우미
package.name = pillhelper
package.domain = org.example

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,mp3,wav
version = 1.0
requirements = python3,kivy,numpy

android.permissions = RECORD_AUDIO,WRITE_EXTERNAL_STORAGE
android.api = 33
android.minapi = 21
android.archs = arm64-v8a

# SDK 경로 강제 지정 (중요!)
android.sdk_path = /Users/mola/Library/Android/sdk
android.ndk_path = /Users/mola/Library/Android/sdk/ndk/25.2.9519653

# Java 경로 (Java 17 추천)
android.gradle_dependencies =

[buildozer]
log_level = 2

# SDK 라이선스 자동 수락
android.accept_sdk_license = True

# cmdline-tools 사용 강제
p4a.bootstrap = sdl2
