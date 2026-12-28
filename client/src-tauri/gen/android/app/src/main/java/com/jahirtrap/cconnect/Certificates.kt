package com.jahirtrap.cconnect

import android.net.http.X509TrustManagerExtensions
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

private const val KEY_TYPE = "RSA"

object Certificates {
  init {
    System.loadLibrary("cconnect_lib")
  }

  private val system by lazy {
    val factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
    factory.init(null as KeyStore?)
    X509TrustManagerExtensions(factory.trustManagers.firstNotNullOf { it as? X509TrustManager })
  }

  private val reader by lazy { CertificateFactory.getInstance("X.509") }

  @JvmStatic external fun register()

  @JvmStatic
  fun trusted(chain: Array<ByteArray>, host: String): Boolean = runCatching {
    val certificates = chain.map { reader.generateCertificate(it.inputStream()) as X509Certificate }
    system.checkServerTrusted(certificates.toTypedArray(), KEY_TYPE, host)
  }.isSuccess
}
