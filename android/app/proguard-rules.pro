# Add project specific ProGuard rules here.
# Keep all sherpa-onnx JNI classes and fields intact so C++ GetFieldID/FindClass never fails in release builds.
-keep class com.k2fsa.sherpa.onnx.** { *; }
-keepclassmembers class com.k2fsa.sherpa.onnx.** { *; }

# Keep Shizuku binder interfaces intact.
-keep class rikka.shizuku.** { *; }
-keep class moe.shizuku.** { *; }
