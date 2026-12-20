[app]
title = KAI
package.name = kai
package.domain = org.kaiassistant
source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,json,atlas
version = 5.1
requirements = python3,kivy==2.3.0
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.permissions =
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
