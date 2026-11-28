[app]
title = EasyControl
package.name = easycontrol
package.domain = org.easycontrol
source.dir = .
source.include_exts = py,kv,png,atlas,json
version = 0.1.0
requirements = python3,kivy==2.3.1
orientation = portrait,landscape
android.permissions = INTERNET,RECORD_AUDIO,WAKE_LOCK
android.api = 35
android.minapi = 26
android.ndk = 25b
p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 1
