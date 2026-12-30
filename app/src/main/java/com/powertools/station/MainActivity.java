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
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import java.util.ArrayList;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;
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
    private static final int REQ_MIC = 42;
    private static final int REQ_STORAGE = 43;
    private String pendingDlUrl, pendingDlName;
    private static final String LOCAL = "http://127.0.0.1:5199";
    private static final String DEMO = "file:///android_asset/demo.html";

    private WebView web;
    private SwipeRefreshLayout swipe;
    private ProgressBar bar;
    private View splash;
    private GeolocationPermissions.Callback geoCallback;
    private String geoOrigin;
    private PermissionRequest pendingWebPermission;
    private boolean showingError = false;
    private SpeechRecognizer recognizer;
    private String pendingLang;
    private boolean heard;
    private TextToSpeech tts;
    private boolean ttsReady;
    private Runnable pendingSpeech;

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
        splash = buildSplash();
        root.addView(splash, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        splash.postDelayed(this::hideSplash, 12000);
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUseWideViewPort(true);          // honour the page's width=device-width setting
        s.setLoadWithOverviewMode(false);    // never shrink or enlarge the page to fit
        s.setTextZoom(100);                  // ignore the phone's large-text setting so layouts fit
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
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
                v.postDelayed(MainActivity.this::hideSplash, 350);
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
                // camera for scanning tickets at the gate, microphone for voice
                boolean wantsMic = false;
                for (String r : request.getResources()) if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) wantsMic = true;
                String need = wantsMic ? Manifest.permission.RECORD_AUDIO : Manifest.permission.CAMERA;
                if (ContextCompat.checkSelfPermission(MainActivity.this, need) == PackageManager.PERMISSION_GRANTED) {
                    request.grant(request.getResources());
                } else {
                    pendingWebPermission = request;
                    ActivityCompat.requestPermissions(MainActivity.this, new String[]{need}, REQ_PERMS);
                }
            }
        });

        web.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public void connect() {
                runOnUiThread(() -> askServer(false));
            }
            @android.webkit.JavascriptInterface
            public void print() {
                runOnUiThread(() -> printPage());
            }
        }, "PT");
        web.addJavascriptInterface(new VoiceBridge(), "PTVoice");
        web.setDownloadListener((url, ua, disp, mime, len) -> {
            String name = android.webkit.URLUtil.guessFileName(url, disp, mime);
            if (mime != null && mime.contains("pdf") && !name.toLowerCase().endsWith(".pdf")) name += ".pdf";
            saveDownload(url, name, mime == null || mime.isEmpty() ? "application/pdf" : mime);
        });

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
            String why = "";
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
                Python.getInstance().getModule("launcher").callAttr("start", getFilesDir().getAbsolutePath(), 5199);
                ok = true;
            } catch (Throwable t) {
                ok = false;
                why = String.valueOf(t.getMessage() == null ? t.toString() : t.getMessage());
                if (why.length() > 600) why = why.substring(0, 600);
            }
            final boolean up = ok; final String reason = why;
            runOnUiThread(() -> {
                bar.setVisibility(View.GONE);
                web.loadUrl(up ? LOCAL : DEMO);
                if (!up) {
                    new AlertDialog.Builder(MainActivity.this)
                            .setTitle("The station could not start")
                            .setMessage("Please close the app completely and open it again. If this keeps happening, send this text to support:\n\n"
                                    + "Phone: " + android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL + ", Android " + android.os.Build.VERSION.RELEASE
                                    + ", " + android.os.Build.SUPPORTED_ABIS[0] + "\n" + reason)
                            .setPositiveButton("Try again", (d, w) -> startLocal())
                            .setNegativeButton("Close", null)
                            .show();
                }
            });
        }).start();
    }

    private View buildSplash() {
        final float d = getResources().getDisplayMetrics().density;
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM, new int[]{0xFF1B0E5C, 0xFF0B0916, 0xFF07060D});
        FrameLayout f = new FrameLayout(this) {
            private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            @Override protected void dispatchDraw(android.graphics.Canvas c) {
                p.setStyle(android.graphics.Paint.Style.STROKE);
                p.setStrokeWidth(78 * d);
                p.setColor(0x884A1CFF);
                c.drawCircle(70 * d, 30 * d, 250 * d, p);           // violet arc, as on the menu
                p.setStyle(android.graphics.Paint.Style.FILL);
                p.setColor(0x557A52FF);
                int w = getWidth(), h = getHeight();
                for (float y = h * 0.55f; y < h; y += 18 * d)        // dotted mesh
                    for (float x = 9 * d; x < w; x += 18 * d) c.drawCircle(x, y, 1.3f * d, p);
                super.dispatchDraw(c);
            }
        };
        f.setWillNotDraw(false);
        f.setBackground(bg);
        android.widget.LinearLayout col = new android.widget.LinearLayout(this);
        col.setOrientation(android.widget.LinearLayout.VERTICAL);
        col.setGravity(android.view.Gravity.CENTER);
        android.widget.ImageView logo = new android.widget.ImageView(this);
        logo.setImageResource(R.mipmap.ic_launcher);
        col.addView(logo, new android.widget.LinearLayout.LayoutParams((int) (112 * d), (int) (112 * d)));
        TextView name = new TextView(this);
        name.setText("POWER TOOLS LOGISTICS");
        name.setTextColor(0xFFFFD52E); name.setTextSize(18); name.setTypeface(null, android.graphics.Typeface.BOLD);
        name.setGravity(android.view.Gravity.CENTER); name.setPadding(0, (int) (22 * d), 0, (int) (4 * d));
        col.addView(name);
        TextView mot = new TextView(this);
        mot.setText("Culture of Continuous Improvement");
        mot.setTextColor(0xCCFFFFFF); mot.setTextSize(13); mot.setTypeface(null, android.graphics.Typeface.ITALIC);
        mot.setGravity(android.view.Gravity.CENTER);
        col.addView(mot);
        TextView msg = new TextView(this);
        msg.setText("Getting your bus station ready...");
        msg.setTextColor(0x99FFFFFF); msg.setTextSize(13); msg.setGravity(android.view.Gravity.CENTER);
        msg.setPadding(0, (int) (28 * d), 0, (int) (10 * d));
        col.addView(msg);
        ProgressBar pb = new ProgressBar(this);
        pb.getIndeterminateDrawable().setColorFilter(0xFFFFD52E, android.graphics.PorterDuff.Mode.SRC_IN);
        col.addView(pb, new android.widget.LinearLayout.LayoutParams((int) (36 * d), (int) (36 * d)));
        f.addView(col, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, android.view.Gravity.CENTER));
        TextView by = new TextView(this);
        by.setText("Powered by Valinor"); by.setTextColor(0x88FFFFFF); by.setTextSize(11);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, android.view.Gravity.BOTTOM | android.view.Gravity.CENTER_HORIZONTAL);
        lp.bottomMargin = (int) (28 * d);
        f.addView(by, lp);
        f.setClickable(true);
        return f;
    }

    private void hideSplash() {
        if (splash == null) return;
        final View s = splash; splash = null;
        s.animate().alpha(0f).setDuration(350).withEndAction(() -> s.setVisibility(View.GONE)).start();
    }

    /** Prints the page on screen, or saves it as a PDF (the phone's print screen offers both). */
    private void printPage() {
        try {
            android.print.PrintManager pm = (android.print.PrintManager) getSystemService(PRINT_SERVICE);
            pm.print("Ticket", web.createPrintDocumentAdapter("Ticket"), new android.print.PrintAttributes.Builder().build());
        } catch (Throwable t) {
            android.widget.Toast.makeText(this, "Could not open the print screen.", android.widget.Toast.LENGTH_LONG).show();
        }
    }

    /** Saves a download (the PDF ticket) into the phone's Downloads folder and opens it. */
    private void saveDownload(final String url, final String name, final String mime) {
        if (android.os.Build.VERSION.SDK_INT < 29
                && ActivityCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingDlUrl = url; pendingDlName = name;
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQ_STORAGE);
            return;
        }
        android.widget.Toast.makeText(this, "Saving your ticket...", android.widget.Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                String ck = android.webkit.CookieManager.getInstance().getCookie(url);
                if (ck != null) c.setRequestProperty("Cookie", ck);
                c.setConnectTimeout(15000); c.setReadTimeout(30000);
                java.io.InputStream in = c.getInputStream();
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[8192]; int n;
                while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                in.close();
                byte[] data = bo.toByteArray();
                final Uri uri; final String where;
                if (android.os.Build.VERSION.SDK_INT >= 29) {
                    android.content.ContentValues cv = new android.content.ContentValues();
                    cv.put(android.provider.MediaStore.Downloads.DISPLAY_NAME, name);
                    cv.put(android.provider.MediaStore.Downloads.MIME_TYPE, mime);
                    cv.put(android.provider.MediaStore.Downloads.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS);
                    Uri u = getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    java.io.OutputStream os = getContentResolver().openOutputStream(u);
                    os.write(data); os.close();
                    uri = u; where = "Downloads";
                } else {
                    java.io.File dir = android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS);
                    dir.mkdirs();
                    java.io.File f = new java.io.File(dir, name);
                    java.io.FileOutputStream fo = new java.io.FileOutputStream(f);
                    fo.write(data); fo.close();
                    uri = androidx.core.content.FileProvider.getUriForFile(this, getPackageName() + ".files", f); where = "Downloads";
                    android.media.MediaScannerConnection.scanFile(this, new String[]{f.getAbsolutePath()}, null, null);
                }
                runOnUiThread(() -> {
                    android.widget.Toast.makeText(this, "Saved in " + where + ": " + name, android.widget.Toast.LENGTH_LONG).show();
                    try {
                        Intent i = new Intent(Intent.ACTION_VIEW);
                        i.setDataAndType(uri, mime);
                        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(i);
                    } catch (Throwable ignored) { }
                });
            } catch (Throwable t) {
                try {      // could not write to Downloads: keep a copy inside the app and offer to share it (WhatsApp, Drive, Files...)
                    java.net.HttpURLConnection c2 = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                    String ck2 = android.webkit.CookieManager.getInstance().getCookie(url);
                    if (ck2 != null) c2.setRequestProperty("Cookie", ck2);
                    c2.setConnectTimeout(15000); c2.setReadTimeout(30000);
                    java.io.InputStream in2 = c2.getInputStream();
                    java.io.File dir2 = new java.io.File(getCacheDir(), "tickets"); dir2.mkdirs();
                    final java.io.File f2 = new java.io.File(dir2, name);
                    java.io.FileOutputStream fo2 = new java.io.FileOutputStream(f2);
                    byte[] b2 = new byte[8192]; int n2;
                    while ((n2 = in2.read(b2)) > 0) fo2.write(b2, 0, n2);
                    fo2.close(); in2.close();
                    final Uri u2 = androidx.core.content.FileProvider.getUriForFile(this, getPackageName() + ".files", f2);
                    runOnUiThread(() -> {
                        try {
                            Intent s = new Intent(Intent.ACTION_SEND);
                            s.setType(mime); s.putExtra(Intent.EXTRA_STREAM, u2);
                            s.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                            startActivity(Intent.createChooser(s, "Save or share your ticket"));
                        } catch (Throwable x) {
                            android.widget.Toast.makeText(this, "Could not save the ticket. Please take a screenshot of it.", android.widget.Toast.LENGTH_LONG).show();
                        }
                    });
                } catch (Throwable t2) {
                    runOnUiThread(() -> android.widget.Toast.makeText(this, "Could not save the ticket. Please take a screenshot of it.", android.widget.Toast.LENGTH_LONG).show());
                }
            }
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
        if (code == REQ_STORAGE) {
            String u = pendingDlUrl, nm = pendingDlName; pendingDlUrl = null;
            if (u != null) {
                if (results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) saveDownload(u, nm, "application/pdf");
                else android.widget.Toast.makeText(this, "Allow storage so your ticket can be saved to Downloads.", android.widget.Toast.LENGTH_LONG).show();
            }
            return;
        }
        if (code == REQ_MIC) {
            String l = pendingLang; pendingLang = null;
            if (ok && l != null) startListening(l); else { js("error", "not-allowed"); js("end", ""); }
            return;
        }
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
    protected void onDestroy() {
        try { if (recognizer != null) recognizer.destroy(); } catch (Throwable ignored) { }
        try { if (tts != null) tts.shutdown(); } catch (Throwable ignored) { }
        super.onDestroy();
    }

    /** Sends an event to the page: the web side listens in window.PTVoiceCb. */
    private void js(String ev, String data) {
        final String code = "window.PTVoiceCb&&PTVoiceCb(" + JSONObject.quote(ev) + "," + JSONObject.quote(data == null ? "" : data) + ")";
        runOnUiThread(() -> web.evaluateJavascript(code, null));
    }

    /** The phone's own speech recogniser. The web view has none, so the page talks to this. */
    private void startListening(String lang) {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            pendingLang = lang;
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { js("error", "service-not-allowed"); js("end", ""); return; }
        try { if (recognizer != null) recognizer.destroy(); } catch (Throwable ignored) { }
        heard = false;
        recognizer = SpeechRecognizer.createSpeechRecognizer(this);
        recognizer.setRecognitionListener(new RecognitionListener() {
            private boolean over = false;
            private void finish() { if (!over) { over = true; js("end", ""); } }
            @Override public void onReadyForSpeech(Bundle b) { js("start", ""); }
            @Override public void onBeginningOfSpeech() { }
            @Override public void onRmsChanged(float v) { }
            @Override public void onBufferReceived(byte[] b) { }
            @Override public void onEndOfSpeech() { }
            @Override public void onEvent(int i, Bundle b) { }
            @Override public void onPartialResults(Bundle b) {
                ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                if (l != null && !l.isEmpty()) js("partial", l.get(0));
            }
            @Override public void onResults(Bundle b) {
                ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                float[] c = b.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES);
                try {
                    JSONObject o = new JSONObject(); JSONArray a = new JSONArray(), k = new JSONArray();
                    if (l != null) for (int i = 0; i < l.size(); i++) { a.put(l.get(i)); k.put(c != null && i < c.length ? c[i] : 0); }
                    o.put("alts", a); o.put("conf", k);
                    if (a.length() == 0) js("error", "no-match"); else js("result", o.toString());
                } catch (Exception e) { js("error", "no-match"); }
                finish();
            }
            @Override public void onError(int e) {
                String m;
                switch (e) {
                    case SpeechRecognizer.ERROR_NETWORK_TIMEOUT: case SpeechRecognizer.ERROR_NETWORK: case SpeechRecognizer.ERROR_SERVER: m = "network"; break;
                    case SpeechRecognizer.ERROR_AUDIO: m = "audio-capture"; break;
                    case SpeechRecognizer.ERROR_SPEECH_TIMEOUT: m = "no-speech"; break;
                    case SpeechRecognizer.ERROR_NO_MATCH: m = "no-match"; break;
                    case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS: m = "not-allowed"; break;
                    case 12: case 13: m = "language-not-supported"; break;
                    default: m = "aborted";
                }
                js("error", m); finish();
            }
        });
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang);
        i.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5);
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getPackageName());
        try { recognizer.startListening(i); } catch (Throwable t) { js("error", "audio-capture"); js("end", ""); }
    }

    private void speakNow(String text, String lang, float rate, float pitch) {
        if (tts == null) {
            pendingSpeech = () -> speakNow(text, lang, rate, pitch);
            tts = new TextToSpeech(this, status -> {
                ttsReady = status == TextToSpeech.SUCCESS;
                if (!ttsReady) { js("ttsdone", ""); return; }
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String id) { }
                    @Override public void onDone(String id) { js("ttsdone", ""); }
                    @Override public void onError(String id) { js("ttsdone", ""); }
                });
                Runnable r = pendingSpeech; pendingSpeech = null; if (r != null) r.run();
            });
            return;
        }
        if (!ttsReady) { pendingSpeech = () -> speakNow(text, lang, rate, pitch); return; }
        try {
            int r = tts.setLanguage(Locale.forLanguageTag(lang));
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.ENGLISH);
            tts.setSpeechRate(rate); tts.setPitch(pitch);
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "pt" + System.nanoTime());
        } catch (Throwable t) { js("ttsdone", ""); }
    }

    /** What the web page can call (window.PTVoice). */
    private class VoiceBridge {
        @android.webkit.JavascriptInterface public boolean available() { return SpeechRecognizer.isRecognitionAvailable(MainActivity.this); }
        @android.webkit.JavascriptInterface public void listen(final String lang) { runOnUiThread(() -> startListening(lang == null || lang.isEmpty() ? "en-ZA" : lang)); }
        @android.webkit.JavascriptInterface public void stopListening() { runOnUiThread(() -> { try { if (recognizer != null) recognizer.stopListening(); } catch (Throwable ignored) { } }); }
        @android.webkit.JavascriptInterface public void cancel() { runOnUiThread(() -> { try { if (recognizer != null) recognizer.cancel(); } catch (Throwable ignored) { } }); }
        @android.webkit.JavascriptInterface public boolean canSpeak() { return true; }
        @android.webkit.JavascriptInterface public void speak(final String text, final String lang, final float rate, final float pitch) { runOnUiThread(() -> speakNow(text, lang == null ? "en-GB" : lang, rate, pitch)); }
        @android.webkit.JavascriptInterface public void stopSpeak() { runOnUiThread(() -> { try { if (tts != null) tts.stop(); } catch (Throwable ignored) { } }); }
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }
}
