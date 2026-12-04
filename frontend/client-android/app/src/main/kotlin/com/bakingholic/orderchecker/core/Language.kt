package com.bakingholic.orderchecker.core

import android.content.Context
import android.content.res.Configuration
import android.os.LocaleList
import androidx.core.content.edit
import java.util.Locale

/**
 * The app's language. It belongs to the worker (V2_LOCALIZATION_DELTA round 4, LQ3): the server
 * hands it out as the access token's `lang` claim and the worker changes it on Device info.
 * Indonesian is the default (LQ1) and lives in `res/values/`; English is `res/values-en/`. The
 * device's system language is ignored (LQ2).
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

        /** The server's form (`"id"`, `"en"`); unknown or missing → the default (P-40). */
        fun fromTag(tag: String?): Language = entries.firstOrNull { it.tag == tag } ?: DEFAULT
    }
}

/** What happened to the session, as far as the language on screen goes (P-41). */
sealed interface SessionChange {
    /** Password login, an approved login request or the admin's direct switch: the new token's claim. */
    data class Started(val claim: Language) : SessionChange

    /**
     * Stored tokens at app start: their claim. A change made elsewhere reached that token at the
     * last refresh, so an app restart is a session start too (LQ19).
     */
    data class Restored(val claim: Language) : SessionChange

    /** A token refresh. */
    data object Refreshed : SessionChange

    /** Logout, a revoked device, a session the server ended, or no session at start. */
    data object Ended : SessionChange

    /** The worker's own choice, saved on the server (P-42: only after the save succeeded). */
    data class Saved(val language: Language) : SessionChange
}

/**
 * The language to show after [change], given the one on screen now (P-41, LQ16, LQ19): a session
 * start (including an app restart) shows the worker's language from the token; a refresh keeps
 * the one on screen (a change made elsewhere waits for the next session start); with no worker
 * it is Indonesian.
 */
fun languageAfter(change: SessionChange, shown: Language): Language = when (change) {
    is SessionChange.Started -> change.claim
    is SessionChange.Restored -> change.claim
    SessionChange.Refreshed -> shown
    SessionChange.Ended -> Language.DEFAULT
    is SessionChange.Saved -> change.language
}

/**
 * The language on screen: plain key-value storage, read synchronously before the first screen
 * (P-37; DataStore is async). Not a secret, so no encryption. A local copy of the worker's
 * language, written by the session (P-41). The key is new with T10.8, so a device set to English
 * in the old hidden settings is not carried over (LQ20).
 */
class LanguageStore(private val read: () -> String?, private val write: (String) -> Unit) {
    var language: Language
        get() = Language.parse(read())
        set(value) = write(value.name)

    companion object {
        private const val PREFS = "ui_prefs"
        private const val KEY = "worker_language"

        /** The hidden-settings choice before T10.8 (LQ16, LQ20), dropped on first use. */
        private const val OLD_KEY = "language"

        fun from(context: Context): LanguageStore {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            if (prefs.contains(OLD_KEY)) prefs.edit { remove(OLD_KEY) }
            return LanguageStore(
                read = { prefs.getString(KEY, null) },
                write = { prefs.edit { putString(KEY, it) } },
            )
        }

        /** Kept in memory only (tests). */
        fun inMemory(initial: Language? = null): LanguageStore {
            var value = initial?.name
            return LanguageStore(read = { value }, write = { value = it })
        }
    }
}

/** A context whose resources use [language], whatever the system language is. */
fun Context.withLanguage(language: Language): Context {
    val config = Configuration(resources.configuration)
    config.setLocales(LocaleList(language.locale))
    return createConfigurationContext(config)
}
