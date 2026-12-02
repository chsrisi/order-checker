package com.bakingholic.orderchecker.core

import android.content.Context
import android.content.res.Configuration
import android.os.LocaleList
import androidx.core.content.edit
import java.util.Locale

/**
 * The app's language, chosen in the hidden settings (V2_LOCALIZATION_DELTA LQ2). Indonesian is
 * the default (LQ1) and lives in `res/values/`; English is `res/values-en/`. The device's system
 * language is ignored.
 */
enum class Language(val tag: String) {
    ID("id"),
    EN("en"),
    ;

    val locale: Locale get() = Locale.forLanguageTag(tag)

    companion object {
        val DEFAULT = ID

        /** Unknown or missing → the default, so a bad value never breaks the start. */
        fun parse(value: String?): Language = entries.firstOrNull { it.name == value } ?: DEFAULT
    }
}

/**
 * Where the choice is kept: plain key-value storage, read synchronously before the first screen
 * (P-37; DataStore is async). Not a secret, so no encryption.
 */
class LanguageStore(private val read: () -> String?, private val write: (String) -> Unit) {
    var language: Language
        get() = Language.parse(read())
        set(value) = write(value.name)

    companion object {
        private const val PREFS = "ui_prefs"
        private const val KEY = "language"

        fun from(context: Context): LanguageStore {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            return LanguageStore(
                read = { prefs.getString(KEY, null) },
                write = { prefs.edit { putString(KEY, it) } },
            )
        }
    }
}

/** A context whose resources use [language], whatever the system language is. */
fun Context.withLanguage(language: Language): Context {
    val config = Configuration(resources.configuration)
    config.setLocales(LocaleList(language.locale))
    return createConfigurationContext(config)
}
