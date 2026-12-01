package com.bakingholic.orderchecker.core

import android.content.res.Resources
import androidx.annotation.PluralsRes
import androidx.annotation.StringRes
import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalResources

/**
 * Text built outside Compose (controllers, view models), resolved in the UI in the app's
 * language (V2_LOCALIZATION_SPEC L2). [Raw] carries text that is already final: a server
 * `detail`, a name, a code.
 */
sealed interface UiText {
    /** Text that needs no translation: a server `detail`, a name, a code. */
    data class Raw(val value: String) : UiText

    /** Arguments may be [UiText] themselves; they are resolved first. */
    data class Res(@param:StringRes val id: Int, val args: List<Any> = emptyList()) : UiText

    data class Plural(@param:PluralsRes val id: Int, val count: Int, val args: List<Any> = listOf(count)) : UiText

    /** Parts shown one after the other ("Pick · Toko Sinar · 1/2 done"). */
    data class Concat(val parts: List<UiText>, val separator: String = " ") : UiText

    fun resolve(strings: Strings): String = when (this) {
        is Raw -> value
        is Res -> strings.get(id, args.map { it.resolved(strings) })
        is Plural -> strings.quantity(id, count, args.map { it.resolved(strings) })
        is Concat -> parts.map { it.resolve(strings) }.filter { it.isNotEmpty() }.joinToString(separator)
    }

    companion object {
        fun res(@StringRes id: Int, vararg args: Any): UiText = Res(id, args.toList())

        fun join(vararg parts: UiText?, separator: String = " "): UiText = Concat(parts.filterNotNull(), separator)
    }
}

private fun Any.resolved(strings: Strings): Any = if (this is UiText) resolve(strings) else this

/** The two resource lookups [UiText] needs, so it resolves in unit tests without Android. */
interface Strings {
    fun get(@StringRes id: Int, args: List<Any>): String
    fun quantity(@PluralsRes id: Int, count: Int, args: List<Any>): String
}

class ResourceStrings(private val resources: Resources) : Strings {
    override fun get(id: Int, args: List<Any>): String =
        if (args.isEmpty()) resources.getString(id) else resources.getString(id, *args.toTypedArray())

    override fun quantity(id: Int, count: Int, args: List<Any>): String =
        resources.getQuantityString(id, count, *args.toTypedArray())
}

@Composable
fun UiText.asString(): String = resolve(ResourceStrings(LocalResources.current))
