package com.powertools.station;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.webkit.GeolocationPermissions;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.view.Gravity;
import android.widget.EditText;
import android.widget.TextView;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;
import android.widget.FrameLayout;
import android.widget.ProgressBar;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/**
 * Station app (trial version). It opens the Station system at the address saved on the phone.
 * The address can be changed at any time: three dots menu > Change server address.
 */
public class MainActivity extends AppCompatActivity {

    private static final String PREFS = "station_app";
    private static final String KEY_SERVER = "server";
    private static final int REQ_PERMS = 41;
    private static final String LOCAL = "http://127.0.0.1:5199";
    private static final String DEMO = "file:///android_asset/demo.html";

    private WebView web;
    private SwipeRefreshLayout swipe;
    private ProgressBar bar;
    private GeolocationPermissions.Callback geoCallback;
    private String geoOrigin;
    private PermissionRequest pendingWebPermission;
    private boolean showingError = false;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        FrameLayout root = new FrameLayout(this);
        web = new WebView(this);
        swipe = new SwipeRefreshLayout(this);
        swipe.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        swipe.setColorSchemeColors(Color.parseColor("#F5C400"), Color.BLACK);
        swipe.setOnRefreshListener(() -> { web.reload(); swipe.postDelayed(() -> swipe.setRefreshing(false), 1200); });
        swipe.setOnChildScrollUpCallback((parent, child) -> web.getScrollY() > 0);
        root.addView(swipe, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));


        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setVisibility(View.GONE);
        root.addView(bar, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, 8));
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setLoadWithOverviewMode(true);
        s.setUserAgentString(s.getUserAgentString() + " StationApp/1.0");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("file".equals(u.getScheme())) return false; // built-in demo pages
                String scheme = u.getScheme() == null ? "" : u.getScheme();
                String host = u.getHost() == null ? "" : u.getHost();
                Uri base = Uri.parse(server().isEmpty() ? LOCAL : server());
                if ((scheme.equals("http") || scheme.equals("https")) && host.equalsIgnoreCase(base.getHost() == null ? "" : base.getHost())) {
                    return false; // stay inside the app
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u)); // phone calls, WhatsApp, Tingg, other sites
                } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onPageStarted(WebView v, String url, Bitmap favicon) {
                showingError = false;
                bar.setVisibility(View.VISIBLE);
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                bar.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame() && !showingError) {
                    showingError = true;
                    bar.setVisibility(View.GONE);
                    new AlertDialog.Builder(MainActivity.this)
                            .setTitle("Cannot reach Powertools")
                            .setMessage("Check that the phone has internet and that this address is right:\n\n" + server())
                            .setPositiveButton("Try again", (d, w) -> web.loadUrl(server().isEmpty() ? LOCAL : server()))
                            .setNeutralButton("Change address", (d, w) -> askServer(false))
                            .setNegativeButton("Close", null)
                            .show();
                }
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView v, int p) {
                bar.setProgress(p);
            }

            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback cb) {
                if (ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
                    cb.invoke(origin, true, false);
                } else {
                    geoCallback = cb;
                    geoOrigin = origin;
                    ActivityCompat.requestPermissions(MainActivity.this, new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_PERMS);
                }
            }

            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // camera for scanning tickets at the gate
                if (ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                    request.grant(request.getResources());
                } else {
                    pendingWebPermission = request;
                    ActivityCompat.requestPermissions(MainActivity.this, new String[]{Manifest.permission.CAMERA}, REQ_PERMS);
                }
            }
        });

        web.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public void connect() {
                runOnUiThread(() -> askServer(false));
            }
        }, "PT");

        if (server().isEmpty()) {
            if (savedInstanceState == null) startLocal(); else web.restoreState(savedInstanceState);
        } else if (savedInstanceState == null) {
            web.loadUrl(server());
        } else {
            web.restoreState(savedInstanceState);
        }
    }

    /** Runs the real Station system inside the phone (offline trial). Falls back to the simple demo page. */
    private void startLocal() {
        bar.setVisibility(View.VISIBLE);
        new Thread(() -> {
            boolean ok = false;
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
                Python.getInstance().getModule("launcher").callAttr("start", getFilesDir().getAbsolutePath(), 5199);
                ok = true;
            } catch (Throwable t) {
                ok = false;
            }
            final boolean up = ok;
            runOnUiThread(() -> {
                bar.setVisibility(View.GONE);
                web.loadUrl(up ? LOCAL : DEMO);
            });
        }).start();
    }

    private String base() { return server().isEmpty() ? LOCAL : server(); }

    private String server() {
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        String v = p.getString(KEY_SERVER, null);
        if (v == null) v = getString(R.string.default_server);
        return v == null ? "" : v.trim();
    }

    /** Asks for the address of the Station system and saves it on the phone. */
    private void askServer(boolean first) {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("https://your-station-address");
        input.setText(server());
        input.setSelection(input.getText().length());
        AlertDialog.Builder b = new AlertDialog.Builder(this)
                .setTitle(first ? "Enter the Powertools address" : "Connect to your live system")
                .setMessage("Type the web address of the Powertools station system, for example the address you use in the phone browser.")
                .setView(input)
                .setCancelable(!first)
                .setPositiveButton("Save", (d, w) -> {
                    String v = input.getText().toString().trim();
                    if (v.isEmpty()) return;
                    if (!v.startsWith("http://") && !v.startsWith("https://")) v = "https://" + v;
                    while (v.endsWith("/")) v = v.substring(0, v.length() - 1);
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_SERVER, v).apply();
                    web.clearHistory();
                    web.loadUrl(v);
                });
        if (!first) b.setNegativeButton("Cancel", null);
        b.show();
    }

    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(0, 1, 0, "Reload");
        menu.add(0, 2, 1, "Home");
        menu.add(0, 3, 2, "Change server address");
        menu.add(0, 4, 3, "Simple demo page");
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(@NonNull MenuItem item) {
        switch (item.getItemId()) {
            case 1: web.reload(); return true;
            case 2: web.loadUrl(server().isEmpty() ? LOCAL : server()); return true;
            case 4: web.loadUrl(DEMO); return true;
            case 3: askServer(false); return true;
            default: return super.onOptionsItemSelected(item);
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, @NonNull String[] perms, @NonNull int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        boolean ok = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (geoCallback != null) {
            geoCallback.invoke(geoOrigin, ok, false);
            geoCallback = null;
        }
        if (pendingWebPermission != null) {
            if (ok) pendingWebPermission.grant(pendingWebPermission.getResources()); else pendingWebPermission.deny();
            pendingWebPermission = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }
}
