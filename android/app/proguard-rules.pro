# Add project specific ProGuard rules here.
# Keep all sherpa-onnx JNI classes and fields intact so C++ GetFieldID/FindClass never fails in release builds.
-keep class com.k2fsa.sherpa.onnx.** { *; }
-keepclassmembers class com.k2fsa.sherpa.onnx.** { *; }

# Keep Shizuku binder interfaces intact.
-keep class rikka.shizuku.** { *; }
-keep class moe.shizuku.** { *; }

# Keep SIMMU offline llama.cpp JNI bridge classes and callbacks intact.
-keep class com.kirxt.simmu.offline.LlamaNativeBridge { *; }
-keep class com.kirxt.simmu.offline.LlamaNativeBridge$* { *; }
-keepclassmembers class com.kirxt.simmu.offline.LlamaNativeBridge { *; }
