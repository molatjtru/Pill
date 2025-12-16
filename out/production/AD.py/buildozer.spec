[app]

# 타이틀과 패키지 정보
title = PillDetection
package.name = pillDetection
package.domain = org.example

# 소스 설정
source.dir = .
source.main = main.py
source.include_exts = py,png,jpg,kv,atlas,ttf,mp3,wav

# 버전
version = 0.1

# 필수 라이브러리 (numpy, librosa, sounddevice, soundfile 포함)
# (librosa, sounddevice, soundfile 제외)
requirements = python3,kivy


# 안드로이드 권한 (마이크 녹음 + 인터넷)
android.permissions = RECORD_AUDIO,INTERNET

# 화면 방향
orientation = portrait

# 전체화면 여부
fullscreen = 0

# NDK/SDK 경로 (25.2 버전 사용 - 호환성 좋음)
android.sdk_path = /Users/mola/Library/Android/sdk
android.ndk_path = /Users/mola/Library/Android/sdk/ndk/25.2.9519653

# 빌드 아키텍처
android.archs = arm64-v8a, armeabi-v7a

# 백업 허용
android.allow_backup = True

# macOS 관련 (PC에서 실행 테스트용)
osx.python_version = 3
osx.kivy_version = 1.9.1

p4a.branch = develop