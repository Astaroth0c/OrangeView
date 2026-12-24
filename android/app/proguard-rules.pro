# Regras ProGuard do OrangeView (release usa minifyEnabled=false por padrão)
-keep class com.orangeview.app.** { *; }
-keep class retrofit2.** { *; }
-keepattributes Signature
-keepattributes *Annotation*
