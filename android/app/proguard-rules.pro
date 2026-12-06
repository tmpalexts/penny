# Regole minime: il codice usa WebView e AndroidX, nessun modello dati
# serializzato richiede reflection.
-keepattributes *Annotation*
-keep class androidx.webkit.** { *; }
-dontwarn androidx.webkit.**