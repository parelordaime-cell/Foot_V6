[app]
title = FOOT V6.0
package.name = footv6
package.domain = org.pja
source.dir = .
source.include_exts = py,pem,json
version = 6.1
requirements = python3,kivy==2.3.0,openssl,certifi,urllib3
orientation = portrait
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.ndk_api = 21
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 0
