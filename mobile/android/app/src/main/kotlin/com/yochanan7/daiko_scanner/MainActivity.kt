package com.yochanan7.daiko_scanner

import android.app.AlertDialog
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import io.flutter.plugin.common.StandardMethodCodec
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class MainActivity : FlutterActivity() {
    private var firstFrame = false
    private var recovery: AlertDialog? = null
    private val checkStartup = Runnable {
        if (!firstFrame && !isFinishing && !isDestroyed) {
            recovery = AlertDialog.Builder(this)
                .setTitle("Daiko Dokan is taking longer than usual")
                .setMessage("You can retry startup without an internet connection.")
                .setPositiveButton("Retry") { _, _ -> recreate() }
                .setNegativeButton("Close") { _, _ -> finish() }
                .setCancelable(false)
                .show()
        }
    }

    override fun onResume() {
        super.onResume()
        if (!firstFrame) window.decorView.postDelayed(checkStartup, 20000)
    }

    override fun onPause() {
        cancelStartupCheck()
        super.onPause()
    }

    override fun onFlutterUiDisplayed() {
        super.onFlutterUiDisplayed()
        firstFrame = true
        cancelStartupCheck()
    }

    private fun cancelStartupCheck() {
        window.decorView.removeCallbacks(checkStartup)
        recovery?.dismiss()
        recovery = null
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val messenger = flutterEngine.dartExecutor.binaryMessenger
        // No disk or keystore access until the scanner is opened. A serial
        // background queue keeps writes ordered and off the first-frame path.
        val channel = MethodChannel(
            messenger, "daiko/scans", StandardMethodCodec.INSTANCE,
            messenger.makeBackgroundTaskQueue()
        )
        channel.setMethodCallHandler { call, result ->
            try {
                val file = AtomicFile(File(noBackupFilesDir, "scanner-v1"))
                when (call.method) {
                    "load" -> {
                        if (!file.baseFile.exists()) {
                            result.success(null)
                        } else {
                            val bytes = file.readFully()
                            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                            cipher.init(Cipher.DECRYPT_MODE, storageKey(), GCMParameterSpec(128, bytes, 0, 12))
                            result.success(cipher.doFinal(bytes, 12, bytes.size - 12).decodeToString())
                        }
                    }
                    "save" -> {
                        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                        cipher.init(Cipher.ENCRYPT_MODE, storageKey())
                        check(cipher.iv.size == 12)
                        val encrypted = cipher.iv + cipher.doFinal((call.arguments as String).encodeToByteArray())
                        val output = file.startWrite()
                        try {
                            output.write(encrypted)
                            file.finishWrite(output)
                        } catch (error: Exception) {
                            file.failWrite(output)
                            throw error
                        }
                        result.success(null)
                    }
                    "clear" -> {
                        file.delete()
                        check(!file.baseFile.exists())
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            } catch (_: Exception) {
                result.error("storage", "Scanner storage unavailable", null)
            }
        }
    }

    private fun storageKey(): SecretKey {
        val alias = "daiko-scan-queue-v1"
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        val spec = KeyGenParameterSpec.Builder(
            alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        ).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .build()
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(spec)
            generateKey()
        }
    }
}
