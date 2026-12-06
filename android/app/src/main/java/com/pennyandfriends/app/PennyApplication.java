package com.pennyandfriends.app;

import android.app.Application;
import android.webkit.WebView;

/** Configurazione di processo, senza analytics o servizi remoti. */
public final class PennyApplication extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
    }
}