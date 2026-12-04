package com.bakingholic.orderchecker.net

import androidx.annotation.StringRes
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * A backend error answer (docs/API.md "Errors"): the English `detail`, and since T10.3 a stable
 * `code` with `params` (strings) on /v2. An older server sends no code.
 */
data class ServerError(
    val detail: String?,
    val code: String? = null,
    val params: Map<String, String> = emptyMap(),
) {
    /** The app's own wording for [code] in the chosen language, or null when it has none. */
    fun text(): UiText? = errorText(code, params)

    companion object {
        private val json = Json { ignoreUnknownKeys = true }

        /** Never throws: a body that is not an error object gives an empty [ServerError]. */
        fun parse(body: String): ServerError {
            val obj = runCatching { json.parseToJsonElement(body).jsonObject }.getOrNull() ?: return ServerError(null)
            val detail = obj["detail"]?.let { (it as? JsonPrimitive)?.contentOrNull ?: it.toString() }
            val code = (obj["code"] as? JsonPrimitive)?.contentOrNull
            val params = (obj["params"] as? JsonObject)
                ?.mapNotNull { (k, v) -> (v as? JsonPrimitive)?.contentOrNull?.let { k to it } }
                ?.toMap()
                .orEmpty()
            return ServerError(detail, code, params)
        }
    }
}

/** A code's resource and the params that fill its arguments, in order. */
private class Message(@StringRes val id: Int, vararg val params: String)

/**
 * Codes the worker can meet (V2_LOCALIZATION_DELTA LQ4, T10.4). Admin-only codes are left out:
 * an unknown code shows the server's `detail`, so a new server error never breaks the app.
 */
private val MESSAGES: Map<String, Message> = mapOf(
    // orders and picks
    "order_not_found" to Message(R.string.code_order_not_found),
    "order_not_claimed" to Message(R.string.code_order_not_claimed),
    "order_claimed_by_other" to Message(R.string.code_order_claimed_by_other, "owner"),
    "order_completed" to Message(R.string.code_order_completed),
    "order_picking_closed" to Message(R.string.code_order_picking_closed, "status"),
    "admin_cannot_work_orders" to Message(R.string.code_admin_cannot_work_orders),
    "item_not_found" to Message(R.string.code_item_not_found, "sku"),
    "nothing_picked" to Message(R.string.code_nothing_picked, "sku"),
    "pick_quantity_exceeded" to Message(R.string.code_pick_quantity_exceeded, "sku", "picked", "requested"),
    "pick_entry_not_found" to Message(R.string.code_pick_entry_not_found),
    "invalid_quantity" to Message(R.string.code_invalid_quantity),
    "not_enough_stock" to Message(R.string.code_not_enough_stock, "sku", "available", "requested"),
    "duplicate_scan" to Message(R.string.code_duplicate_scan),
    "shopee_fetch_failed" to Message(R.string.code_shopee_fetch_failed),
    "shopee_reauth_required" to Message(R.string.code_shopee_reauth_required),
    // stock
    "negative_stock" to Message(R.string.code_negative_stock),
    "invalid_mode" to Message(R.string.code_invalid_mode),
    "source_location_empty" to Message(R.string.code_source_location_empty),
    "insufficient_stock_at_source" to Message(R.string.code_insufficient_stock_at_source),
    // tasks
    "task_not_found" to Message(R.string.code_task_not_found),
    "task_wrong_type" to Message(R.string.code_task_wrong_type),
    "task_not_open" to Message(R.string.code_task_not_open),
    "task_wrong_item" to Message(R.string.code_task_wrong_item, "sku"),
    "task_wrong_location" to Message(R.string.code_task_wrong_location, "sku", "location"),
    "task_wrong_bin" to Message(R.string.code_task_wrong_bin, "location"),
    "sku_not_on_task" to Message(R.string.code_sku_not_on_task, "sku"),
    "reason_required" to Message(R.string.code_reason_required),
    // login, login requests, device
    "invalid_credentials" to Message(R.string.login_wrong_password),
    "too_many_attempts" to Message(R.string.login_too_many),
    "account_not_allowed" to Message(R.string.login_not_allowed),
    "device_revoked" to Message(R.string.login_device_revoked),
    "device_not_registered" to Message(R.string.request_not_registered),
    "too_many_login_requests" to Message(R.string.request_too_many),
    "login_requests_unavailable" to Message(R.string.request_unavailable),
    "login_request_not_found" to Message(R.string.code_login_request_not_found),
    "login_request_decided" to Message(R.string.code_login_request_decided),
    "clock_off" to Message(R.string.login_clock_off),
    "nonce_used" to Message(R.string.code_nonce_used),
)

/** The codes this app translates (tests check each has its resource and params). */
internal val KNOWN_ERROR_CODES: Set<String> get() = MESSAGES.keys

internal fun errorParams(code: String): List<String> = MESSAGES[code]?.params?.toList().orEmpty()

/** [code] in the chosen language; null if unknown or a param it needs is missing. */
fun errorText(code: String?, params: Map<String, String>): UiText? {
    val message = MESSAGES[code ?: return null] ?: return null
    val args = message.params.map { params[it] ?: return null }
    return UiText.res(message.id, *args.toTypedArray())
}
