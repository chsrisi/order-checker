package com.bakingholic.orderchecker.net

import java.io.IOException

/** No address of the profile answered. */
class ServerUnreachableException(cause: Throwable? = null) : IOException("Server unreachable", cause)

/** The backend wants a newer app (HTTP 426 / WS close 4426). */
class UpgradeRequiredException(val minSupportedVersionCode: Int?) : Exception("Client update required")

/** No valid session any more: the app must show the login screen. */
class NotLoggedInException : Exception("Not logged in")

/** A backend answer other than success, with its `detail` and (T10.3) error code. */
class ApiException(val code: Int, val detail: String?, val error: ServerError = ServerError(detail)) :
    Exception("HTTP $code: ${detail ?: ""}") {
    constructor(code: Int, error: ServerError) : this(code, error.detail, error)
}

/** App-wide events the UI reacts to. */
sealed interface AppEvent {
    data object LoggedOut : AppEvent

    /** The server revoked this device (T8.1): logged out locally, no retry. */
    data object DeviceRevoked : AppEvent

    data class UpgradeRequired(val minSupportedVersionCode: Int?) : AppEvent
}
