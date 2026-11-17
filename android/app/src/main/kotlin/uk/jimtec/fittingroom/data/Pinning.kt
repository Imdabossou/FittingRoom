package uk.jimtec.fittingroom.data

import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import okhttp3.OkHttpClient

/**
 * The home server uses a self-signed certificate, so no certificate authority can vouch for it.
 * Instead the app trusts exactly one certificate: the one whose SHA-256 fingerprint the person
 * confirmed when connecting (the server prints it at start-up). Anything else is refused.
 */
object Pinning {
    fun fingerprint(cert: X509Certificate): String =
        MessageDigest.getInstance("SHA-256").digest(cert.encoded).joinToString(":") { "%02X".format(it) }

    /** Trusts only the certificate with this fingerprint. */
    fun pinned(builder: OkHttpClient.Builder, fingerprint: String): OkHttpClient.Builder {
        val tm = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException()
            override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
                if (chain.isEmpty() || !fingerprint.equals(fingerprint(chain[0]), ignoreCase = true)) {
                    throw CertificateException("This isn't the server you connected to before (its certificate changed).")
                }
            }
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        return builder.trust(tm)
    }

    /**
     * Only for the first look at a new server: accepts any certificate so its fingerprint can be
     * shown to the person. Nothing but a GET of the public /api/info is ever sent over this.
     */
    fun inspecting(builder: OkHttpClient.Builder, seen: (X509Certificate) -> Unit): OkHttpClient.Builder {
        val tm = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException()
            override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
                if (chain.isEmpty()) throw CertificateException("No certificate.")
                seen(chain[0])
            }
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        return builder.trust(tm)
    }

    private fun OkHttpClient.Builder.trust(tm: X509TrustManager): OkHttpClient.Builder {
        val ctx = SSLContext.getInstance("TLS").apply { init(null, arrayOf(tm), SecureRandom()) }
        // The certificate is pinned, so the host name check adds nothing: the server is reached by IP
        // address, which a phone's address book entry or the emulator's 10.0.2.2 may not match.
        return sslSocketFactory(ctx.socketFactory, tm).hostnameVerifier { _, _ -> true }
    }
}
