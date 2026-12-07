package fr.famille.etoiles;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

/**
 * Coque plein écran autour du site de la Banque à étoiles.
 * - Au démarrage et à chaque retour au premier plan : la page est rechargée / resynchronisée
 *   (aucun cache : le serveur est la seule source de vérité).
 * - Pendant que l'appli est ouverte, la page elle-même interroge le serveur toutes les 5 s (sync.js).
 * - Si le serveur est injoignable, une page d'erreur locale réessaie toutes les 5 s.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "etoiles";
    private static final String KEY_URL = "url";
    private static final String PAGE_ERREUR = "file:///android_asset/erreur.html";

    private WebView web;
    private String baseUrl = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        web = new WebView(this);
        setContentView(web, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setAllowFileAccess(true); // pour la page d'erreur locale (assets)

        web.addJavascriptInterface(new Pont(), "EtoilesApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if ("file".equals(u.getScheme())) return false;
                if (memeServeur(u)) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u)); // liens externes : navigateur
                } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && !PAGE_ERREUR.equals(request.getUrl().toString())) {
                    view.loadUrl(PAGE_ERREUR);
                }
            }
        });

        baseUrl = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_URL, "");
        if (baseUrl.isEmpty()) {
            demanderAdresse(true);
        } else {
            charger();
        }
    }

    private boolean memeServeur(Uri u) {
        Uri base = Uri.parse(baseUrl);
        return base.getHost() != null && base.getHost().equalsIgnoreCase(u.getHost())
                && base.getPort() == u.getPort();
    }

    private void charger() {
        if (!baseUrl.isEmpty()) web.loadUrl(baseUrl);
    }

    private static String normaliser(String saisie) {
        String t = saisie == null ? "" : saisie.trim();
        if (t.isEmpty()) return "";
        if (!t.contains("://")) t = "http://" + t;
        while (t.endsWith("/")) t = t.substring(0, t.length() - 1);
        Uri u = Uri.parse(t);
        if (u.getHost() == null || u.getHost().isEmpty()) return "";
        if (!"http".equals(u.getScheme()) && !"https".equals(u.getScheme())) return "";
        return t;
    }

    private void demanderAdresse(final boolean premiereFois) {
        final EditText champ = new EditText(this);
        champ.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        champ.setHint("http://192.168.1.50:8000");
        champ.setText(baseUrl);
        champ.setSelectAllOnFocus(true);

        AlertDialog dialogue = new AlertDialog.Builder(this)
                .setTitle(R.string.titre_adresse)
                .setMessage(R.string.message_adresse)
                .setView(champ)
                .setCancelable(!premiereFois)
                .setPositiveButton(R.string.enregistrer, null) // surchargé ci-dessous pour valider sans fermer
                .setNegativeButton(R.string.annuler, (d, w) -> { if (premiereFois) finish(); })
                .create();
        dialogue.setOnShowListener(d -> dialogue.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String url = normaliser(champ.getText().toString());
            if (url.isEmpty()) {
                Toast.makeText(this, R.string.adresse_invalide, Toast.LENGTH_SHORT).show();
                return;
            }
            baseUrl = url;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_URL, url).apply();
            dialogue.dismiss();
            charger();
        }));
        dialogue.show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        String courante = web.getUrl();
        if (courante != null && courante.startsWith("file:")) {
            charger(); // on était sur la page d'erreur : nouvelle tentative
        } else {
            web.evaluateJavascript("window.etoilesSyncNow && window.etoilesSyncNow()", null);
        }
    }

    @Override
    protected void onPause() {
        // Rien à envoyer : chaque action est enregistrée sur le serveur au moment où elle est faite.
        web.onPause();
        super.onPause();
    }

    @Override
    public void onBackPressed() {
        String courante = web.getUrl();
        if (web.canGoBack() && courante != null && !courante.startsWith("file:")) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    /** Pont JavaScript minimal, utilisé uniquement par la page d'erreur locale. */
    private class Pont {
        @JavascriptInterface
        public void retry() {
            runOnUiThread(MainActivity.this::charger);
        }

        @JavascriptInterface
        public void changeAddress() {
            runOnUiThread(() -> demanderAdresse(false));
        }

        @JavascriptInterface
        public String getAddress() {
            return baseUrl;
        }
    }
}
